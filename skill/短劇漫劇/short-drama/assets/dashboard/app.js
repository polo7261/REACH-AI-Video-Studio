"use strict";

const $ = (id) => (typeof document === "undefined" ? null : document.getElementById(id));
const state = {
  project: null,
  files: [],
  visibleFiles: [],
  status: null,
  selected: null,
  version: null,
  dirty: false,
  saving: false,
  saveSequence: 0,
  loadSequence: 0,
  projectLoadSequence: 0,
  projectSwitching: false,
  apiBase: "",
  view: "preview",
  expandedGroups: new Set(),
};

const ROOT_ROLES = {
  inputs: "sources", "輸入": "sources",
  development: "project", "項目開發": "project",
  bible: "bible", "設定集": "bible",
  episodes: "episodes", "劇集": "episodes",
};

const HIDDEN_ROOTS = new Set([
  ".short-drama", "creator-decisions", "創作者決策", "reviews", "審查",
  "delivery", "交付", "transactions", "事務",
]);

const HIDDEN_FILES = new Set([
  "short-drama.json", "manifest.json", "coverage.json", "delivery-containers.jsonl",
  "screenplay-index.jsonl",
]);

// Reading order inside one group: what the creator wrote, then what was built
// from it. Raw directory order otherwise buries the screenplay below the prompts.
const SECTION_ORDER = ["story", "project", "sources", "analysis", "cast", "visual", "storyboard", "prompts", "production", "review", "other"];

const CONTENT_META = {
  sources: { label: "原始資料", description: "故事原稿與參考內容" },
  analysis: { label: "原著分析", description: "拆原著留下的索引、逐章提取與分集候選" },
  project: { label: "項目設定", description: "故事方向與導演表達" },
  cast: { label: "人物場景", description: "角色、造型、場景與道具" },
  story: { label: "故事與劇本", description: "分集構思、節拍與臺詞" },
  prompts: { label: "生成文案", description: "用於生成圖片、關鍵幀與視頻的文案" },
  visual: { label: "畫面設計", description: "圖片方案與視覺參考" },
  storyboard: { label: "分鏡畫面", description: "鏡頭、關鍵幀與運動" },
  production: { label: "製作成果", description: "項目內已有的圖片、視頻與聲音" },
  review: { label: "審查意見", description: "當前版本的問題、證據與修訂要求" },
  other: { label: "其他內容", description: "放在標準目錄之外的創作文件" },
};

const IMAGE_SUFFIXES = new Set(["png", "jpg", "jpeg", "webp", "gif"]);
const VIDEO_SUFFIXES = new Set(["mp4", "webm", "mov"]);
const AUDIO_SUFFIXES = new Set(["wav", "mp3", "m4a", "aac", "flac", "opus"]);
const GALLERY_IMAGE_LIMIT = 4 * 1024 * 1024;

// Icons are drawn once in index.html's <template> and cloned here. Letting the
// HTML parser own them keeps the SVG namespace out of this file, so the shipped
// tree stays free of anything shaped like a URL.
function iconElement(name, className = "icon") {
  const drawings = [...($("iconTemplates")?.content.children || [])];
  const source = drawings.find((node) => node.dataset.icon === name) ||
    drawings.find((node) => node.dataset.icon === "other");
  if (!source) return element("span", className);
  const icon = source.cloneNode(true);
  icon.setAttribute("class", className);
  return icon;
}

const INTERNAL_KEY_PARTS = [
  "hash", "sha", "path", "ref", "src", "sources", "owner", "schema", "artifact",
  "authority", "lifecycle", "manifest", "checksum", "evidence", "transaction",
  "snapshot", "candidate", "reviewer", "verdict",
];

const INTERNAL_INLINE_VALUE_PATTERNS = [
  /\b[a-f0-9]{20,128}\b/gi,
  /\bshort-drama-[a-z0-9-]+\b/gi,
  /\b(?:[a-z][a-z0-9+.-]*:\/\/|file:)[^\s，。；、）》\]]*/gi,
  /(?:\.short-drama|劇集|設定集|項目開發|輸入|創作者決策|審查|交付|事務|episodes|bible|development|inputs|creator-decisions|reviews|delivery|transactions)[\\/][^\s，。；、）》\]]*/gi,
  /(?:^|[\s(（])(?:[/\\~]|\.\.?[/\\]|[a-z]:[/\\])[^\s，。；、）》\]]*/gi,
];

const INTERNAL_WHOLE_VALUE_PATTERNS = [
  /^(?:[^\\/]+[\\/])+(?:[^\\/]+\.(?:md|txt|jsonl?|ya?ml|mp4|mov|webm|png|jpe?g|webp))$/i,
  /^(?:[^\s\\/]+\\){2,}[^\s\\/]+$/,
];

const INTERNAL_VALUE_TOKENS = new Set([
  "absent", "in_progress", "materialized", "not_run", "pass_with_warnings",
  "not_requested", "provisional", "approve_with_notes", "not_evaluated",
  "delivered", "blocked", "candidate", "artifact", "snapshot", "transaction",
  "accepted", "rejected", "approve", "ready", "pending", "revise", "stale",
  "failed", "fail", "pass",
]);

const INTERNAL_EXACT_KEYS = new Set([
  "build_state", "validation_state", "creator_acceptance", "independent_review",
  "delivery_gate", "active_transaction", "last_action", "project_root", "project_id",
]);

const FILE_LABELS = {
  "readme.md": "項目說明",
  "creative-brief.md": "創作簡報",
  "story-engine.md": "故事引擎",
  "director-brief.md": "導演闡述",
  "adaptation-map.jsonl": "改編要點",
  "series-arc.json": "全劇走向",
  "episode-map.jsonl": "分集安排",
  "characters.jsonl": "人物設定",
  "looks.jsonl": "造型設定",
  "locations.jsonl": "場景設定",
  "location-views.jsonl": "場景視角",
  "props.jsonl": "關鍵道具",
  "prop-states.jsonl": "道具變化",
  "episode-card.json": "本集提要",
  "beats.jsonl": "劇情節拍",
  "screenplay.md": "劇本",
  "劇本.md": "劇本",
  "視覺設定.md": "視覺設定",
  "分鏡.md": "分鏡",
  "圖片提示詞.md": "圖片提示詞",
  "視頻提示詞.md": "視頻提示詞",
  "screenplay-index.jsonl": "場次索引",
  "voice-record-sheet.jsonl": "配音稿",
  "occurrences.jsonl": "出場安排",
  "decisions.jsonl": "畫面選擇",
  "continuity.jsonl": "連續性",
  "image-prompt-specs.jsonl": "圖片生成方案",
  "image-prompts.md": "圖片生成文案",
  "shots.jsonl": "鏡頭表",
  "keyframes.jsonl": "關鍵幀",
  "keyframe-prompts.md": "關鍵幀生成文案",
  "motion-specs.jsonl": "鏡頭運動",
  "video-prompts.md": "視頻生成文案",
};

// The server speaks a fixed English protocol vocabulary. The workspace is
// creator-facing, so each known message gets a Chinese sentence that also says
// what to do next; anything unmapped passes through rather than being hidden.
const FAILURE_COPY = {
  "file changed since it was opened": "這份內容在別處已經更新，請重新打開後再修改。",
  "text file cannot be opened safely": "這份內容暫時無法打開，請刷新後重試。",
  "text file cannot be replaced safely": "這份內容暫時無法保存，請刷新後重試。",
  "file is locked or not writable": "這份文件被其他程序佔用或不可寫；關掉正在用它的程序，或檢查文件權限。",
  "media file cannot be opened safely": "這段畫面暫時無法打開，請刷新後重試。",
  "file type is not editable text": "這種內容不能在工作臺裏直接修改。",
  "content exceeds file limit": "內容太長，無法保存。",
  "file exceeds preview limit": "內容太長，無法在這裏展示。",
  "media exceeds preview limit": "這段畫面太大，無法在這裏預覽。",
  "path is not a file": "找不到這份內容，可能已被移動。",
  "media path is not a file": "找不到這段畫面，可能已被移動。",
  "project not found": "找不到這個項目。",
  "project path changed during the save": "項目位置在保存過程中發生變化，請重新打開。",
  "unsupported preview media": "這種畫面格式無法在這裏預覽。",
  "request body is too large": "內容太長，無法提交。",
  "internal dashboard error": "工作臺遇到問題，請刷新後重試。",
  "invalid dashboard response": "工作臺收到無效數據，請刷新後重試。",
};

function friendlyFailure(message) {
  return FAILURE_COPY[String(message || "").trim()] || String(message || "");
}

// CSS.escape is unavailable in older WebKit; the group keys are our own
// ("project", "episode:EP001") so a conservative escape is enough.
function cssEscape(value) {
  return String(value).replace(/["\\]/g, "\\$&");
}

function creatorTitle(title) {
  return typeof title === "string" && title.trim() ? title.trim() : "未命名短劇";
}

function pathSegments(path) {
  return String(path || "").split("/").filter(Boolean);
}

// Which stage owns a file is recorded in the project state and travels with
// `/api/status`. Path rules stay in charge -- they encode real structure, like
// `assets` under an episode being visual design rather than the asset bible --
// and this map only catches what those rules do not recognise.
const OWNER_SECTIONS = {
  "short-drama": "project",
  "short-drama-novel-analyze": "analysis",
  "short-drama-develop": "project",
  "short-drama-write": "story",
  "short-drama-assets": "cast",
  "short-drama-image-prompts": "prompts",
  "short-drama-storyboard": "storyboard",
  "short-drama-video-prompts": "prompts",
  "short-drama-produce": "production",
  "short-drama-edit": "production",
};

function ownerSection(path) {
  const owner = state.status?.ownership?.[path];
  return owner ? OWNER_SECTIONS[owner] || null : null;
}

function creatorSection(path) {
  const parts = pathSegments(path);
  const first = parts[0] || "";
  const lowerFirst = first.toLowerCase();
  const filename = (parts.at(-1) || "").toLowerCase();
  const creatorReview = ["reviews", "審查"].includes(lowerFirst) && filename.endsWith("-審查.md");
  if (creatorReview) return "review";
  if (!parts.length || HIDDEN_ROOTS.has(first) || HIDDEN_ROOTS.has(lowerFirst)) return null;
  if (HIDDEN_FILES.has(filename)) return null;
  if (parts.length === 1) {
    if (filename === "readme.md") return "project";
    return ownerSection(path) || "other";
  }
  const root = ROOT_ROLES[first] || ROOT_ROLES[lowerFirst];
  // Pulling a novel apart leaves twenty-odd chapter extracts plus the index and
  // the aggregates. They are working material, not something read one file at a
  // time, so they get their own group instead of burying the brief and the map.
  if (parts[1] === "source-analysis") return "analysis";
  if (root === "sources" || root === "project") return root;
  if (root === "bible") return "cast";
  if (root !== "episodes") return ownerSection(path) || "other";
  const area = (parts[2] || "").toLowerCase();
  if (["production", "製作成果"].includes(area)) return "production";
  if (filename === "視覺設定.md") return "cast";
  if (filename === "分鏡.md") return "storyboard";
  if (["圖片提示詞.md", "視頻提示詞.md"].includes(filename)) return "prompts";
  if (filename === "劇本.md") return "story";
  if (/prompts?\.(?:md|jsonl?)$/i.test(filename) || filename.includes("prompt")) return "prompts";
  if (["assets", "資產"].includes(area)) return "visual";
  if (["storyboard", "分鏡"].includes(area)) return "storyboard";
  return "story";
}

function creatorProjection(value) {
  if (typeof value === "string") {
    const normalized = value.trim().toLowerCase();
    if (INTERNAL_VALUE_TOKENS.has(normalized) || INTERNAL_WHOLE_VALUE_PATTERNS.some((pattern) => pattern.test(value.trim()))) return undefined;
    let cleaned = value;
    for (const pattern of INTERNAL_INLINE_VALUE_PATTERNS) cleaned = cleaned.replace(pattern, "");
    cleaned = cleaned.replace(/\s{2,}/g, " ").replace(/\s+([，。；、])/g, "$1").trim();
    return cleaned || undefined;
  }
  if (value === null || typeof value !== "object") return value;
  if (Array.isArray(value)) {
    return value.map(creatorProjection).filter((item) => item !== undefined);
  }
  const projected = {};
  for (const [key, raw] of Object.entries(value)) {
    const normalized = String(key)
      .replace(/([a-z0-9])([A-Z])/g, "$1_$2")
      .toLowerCase()
      .replace(/[^a-z0-9\u4e00-\u9fff]+/g, "_")
      .replace(/^_+|_+$/g, "");
    const keyParts = normalized.split("_").filter(Boolean);
    if (INTERNAL_EXACT_KEYS.has(normalized) || INTERNAL_KEY_PARTS.some((part) => keyParts.includes(part))) continue;
    const child = creatorProjection(raw);
    if (child !== undefined) projected[key] = child;
  }
  return projected;
}

function valueIs(axis, wanted) {
  if (typeof axis === "string") return axis === wanted;
  return Boolean(axis && typeof axis === "object" && Number(axis[wanted]) > 0);
}

function axisOnly(axis, allowed) {
  if (typeof axis === "string") return allowed.includes(axis);
  if (!axis || typeof axis !== "object") return false;
  const active = Object.entries(axis).filter(([, count]) => Number(count) > 0).map(([value]) => value);
  return active.length > 0 && active.every((value) => allowed.includes(value));
}

function creatorStatus(lifecycle, recovery = null) {
  if (!lifecycle || typeof lifecycle !== "object") return ["創作中", "neutral"];
  const simple = lifecycle.artifact_state;
  if (typeof simple === "string" || (simple && typeof simple === "object")) {
    if (valueIs(simple, "revise")) return ["需要修改", "danger"];
    if (valueIs(simple, "update_needed")) return ["需要更新", "warning"];
    if (valueIs(simple, "needs_confirmation")) return ["待你確認", "warning"];
    if (axisOnly(simple, ["approved"])) return ["可以導出", "success"];
    if (valueIs(simple, "accepted") || valueIs(simple, "approved")) return ["已採用", "success"];
    return ["創作中", "neutral"];
  }
  if (
    valueIs(lifecycle.build_state, "failed") ||
    valueIs(lifecycle.build_state, "fail") ||
    valueIs(lifecycle.validation_state, "failed") ||
    valueIs(lifecycle.validation_state, "fail") ||
    valueIs(lifecycle.creator_acceptance, "rejected") ||
    valueIs(lifecycle.independent_review, "rejected") ||
    valueIs(lifecycle.independent_review, "revise")
  ) return ["需要修改", "danger"];
  if (recovery?.needed) return ["需要更新", "warning"];
  if (valueIs(lifecycle.build_state, "stale")) return ["需要更新", "warning"];
  if (valueIs(lifecycle.creator_acceptance, "pending")) return ["待你確認", "warning"];
  const accepted = axisOnly(lifecycle.creator_acceptance, ["accepted"]);
  const reviewed = axisOnly(lifecycle.independent_review, ["approve", "approve_with_notes"]);
  const ready = axisOnly(lifecycle.delivery_gate, ["ready", "delivered"]);
  const built = lifecycle.build_state === undefined || axisOnly(lifecycle.build_state, ["materialized"]);
  const valid = lifecycle.validation_state === undefined || axisOnly(lifecycle.validation_state, ["pass", "pass_with_warnings"]);
  if (accepted && reviewed && ready && built && valid) return ["可以導出", "success"];
  const unfinished =
    valueIs(lifecycle.build_state, "absent") ||
    valueIs(lifecycle.build_state, "in_progress") ||
    valueIs(lifecycle.validation_state, "not_run") ||
    valueIs(lifecycle.independent_review, "not_requested") ||
    valueIs(lifecycle.independent_review, "provisional") ||
    valueIs(lifecycle.delivery_gate, "not_evaluated") ||
    valueIs(lifecycle.delivery_gate, "blocked");
  if (accepted && unfinished) return ["已採用", "neutral"];
  if (accepted) return ["已採用", "success"];
  return ["創作中", "neutral"];
}

function projectRecovery(status) {
  return { needed: Boolean(status?.layout?.mode === "mixed") };
}

function collectEpisodes(files) {
  const episodes = new Map();
  for (const file of files || []) {
    const parts = pathSegments(file.path);
    const root = ROOT_ROLES[parts[0]] || ROOT_ROLES[(parts[0] || "").toLowerCase()];
    if (root !== "episodes" || !parts[1] || !creatorSection(file.path)) continue;
    if (!episodes.has(parts[1])) episodes.set(parts[1], []);
    episodes.get(parts[1]).push(file);
  }
  return [...episodes.entries()]
    .map(([id, episodeFiles]) => ({ id, files: episodeFiles }))
    .sort((left, right) => left.id.localeCompare(right.id, "zh-CN", { numeric: true }));
}

function mediaKind(fileOrPath) {
  const path = typeof fileOrPath === "string" ? fileOrPath : fileOrPath?.path;
  const suffix = String(path || "").split(".").at(-1).toLowerCase();
  if (IMAGE_SUFFIXES.has(suffix)) return "image";
  if (VIDEO_SUFFIXES.has(suffix)) return "video";
  if (AUDIO_SUFFIXES.has(suffix)) return "audio";
  return "media";
}

function formatBytes(value) {
  const bytes = Number(value) || 0;
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(bytes < 10 * 1024 ? 1 : 0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(bytes < 10 * 1024 * 1024 ? 1 : 0)} MB`;
}

function episodePresentation(files) {
  const names = files.map((file) => String(file.path || "").toLowerCase());
  const media = files.filter((file) => file.type === "media").length;
  if (media) return { label: "已有媒體", detail: `${media} 項成果` };
  if (names.some((path) => /(?:video-prompts|視頻提示詞|圖片提示詞)\.md$/.test(path))) return { label: "提示詞就緒", detail: "可在 skill 中確認投產" };
  if (names.some((path) => /\/(?:shots|keyframes)\.jsonl$/.test(path))) return { label: "分鏡中", detail: "鏡頭資料已建立" };
  if (names.some((path) => /(?:screenplay|劇本)\.md$/.test(path))) return { label: "劇本就緒", detail: "可繼續做資產與分鏡" };
  return { label: "籌備中", detail: `${files.length} 項內容` };
}

function projectOverviewModel(files, status) {
  const visible = (files || []).filter((file) => creatorSection(file.path));
  const episodes = collectEpisodes(visible);
  const media = visible.filter((file) => file.type === "media");
  return {
    title: creatorTitle(status?.title),
    episodes,
    media,
    documents: visible.filter((file) => file.type !== "media").length,
  };
}

function savedContentIsCurrent(submitted, current) {
  return submitted === current;
}

function statusRefreshFailureMessage() {
  return "內容已保存，但狀態刷新失敗，請稍後重試";
}

function fileLabel(path) {
  const name = (pathSegments(path).at(-1) || "內容").toLowerCase();
  return FILE_LABELS[name] || name.replace(/\.(md|jsonl?|txt)$/i, "").replace(/[-_]/g, " ");
}

function episodeName(path) {
  const parts = pathSegments(path);
  const root = ROOT_ROLES[parts[0]] || ROOT_ROLES[(parts[0] || "").toLowerCase()];
  return root === "episodes" ? parts[1] : "";
}

function contentGroupKey(file) {
  const episode = episodeName(file?.path);
  return episode ? `episode:${episode}` : "project";
}

function creatorEditable(file) {
  // Mirrors the server's TEXT_EXTENSIONS. Structured files stay editable because
  // the server rejects invalid JSON on save, and subtitles are a shipped feature.
  return Boolean(file?.writable && /\.(md|txt|srt|ass|json|jsonl)$/i.test(file.path));
}

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function button(text, className, action) {
  const node = element("button", className, text);
  node.onclick = action;
  return node;
}

function statusPill(lifecycle, recovery = null) {
  const [label, tone] = creatorStatus(lifecycle, recovery);
  const pill = element("span", "status-pill", label);
  pill.dataset.tone = tone;
  return pill;
}

async function api(path, options) {
  const requestPath = state.apiBase && path.startsWith("/api/") ? `${state.apiBase}${path}` : path;
  const response = await fetch(requestPath, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
  return data;
}

async function establishSession() {
  const hashValue = location.hash.startsWith("#") ? location.hash.slice(1) : "";
  const token = ["home", "creation", "tasks", "export"].includes(hashValue) ? "" : hashValue;
  const storageKey = "shortDramaApiBase";
  if (!token) {
    state.apiBase = sessionStorage.getItem(storageKey) || "";
    return;
  }
  const response = await fetch("/api/session", { method: "POST", headers: { "X-Short-Drama-Token": token } });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
  if (typeof data.apiBase !== "string" || !data.apiBase.startsWith("/_short_drama/")) throw new Error("本機會話響應無效");
  state.apiBase = data.apiBase;
  sessionStorage.setItem(storageKey, state.apiBase);
  history.replaceState(null, "", `${location.pathname}${location.search}`);
}

function flatten(nodes, out = []) {
  for (const node of nodes || []) {
    if (node.type === "directory") flatten(node.children, out);
    else out.push(node);
  }
  return out;
}

function setMessage(text, tone = "neutral") {
  $("message").textContent = text;
  $("message").dataset.tone = tone;
}

function showNotice(text, tone = "warning") {
  const notice = element("div", "notice", text);
  notice.dataset.tone = tone;
  $("notices").replaceChildren(notice);
}

function clearNotice() {
  $("notices").replaceChildren();
}

function renderProjectSummary() {
  $("workspaceStatus").replaceChildren(statusPill(state.status?.lifecycle, projectRecovery(state.status)));
}

function overviewStat(value, label) {
  const card = element("div", "overview-stat");
  card.append(element("strong", "", String(value)), element("span", "", label));
  return card;
}

function mediaContentUrl(file) {
  const path = `/api/media/content?project=${encodeURIComponent(state.project)}&path=${encodeURIComponent(file.path)}`;
  return state.apiBase ? `${state.apiBase}${path}` : path;
}

function mediaCard(file) {
  const kind = mediaKind(file);
  const labels = { image: "圖片", video: "視頻", audio: "聲音", media: "媒體" };
  const card = button("", "media-card", () => openFile(file, true));
  const visual = element("span", "media-card-visual");
  if (kind === "image" && !file.oversize && Number(file.size) <= GALLERY_IMAGE_LIMIT) {
    const image = document.createElement("img");
    image.src = mediaContentUrl(file);
    image.alt = "";
    image.loading = "lazy";
    visual.append(image);
  } else {
    visual.append(iconElement(kind, "icon"));
  }
  visual.append(element("span", "media-card-type", labels[kind]));
  const copy = element("span", "media-card-copy");
  copy.append(
    element("strong", "", fileLabel(file.path)),
    element("small", "", [episodeName(file.path) || "全劇", formatBytes(file.size)].join(" · ")),
  );
  card.append(visual, copy);
  return card;
}

function episodeCard(episode, index) {
  const presentation = episodePresentation(episode.files);
  const card = button("", "episode-card", async () => {
    state.expandedGroups.add(`episode:${episode.id}`);
    const first = orderedForReading(episode.files)[0];
    if (first) await openFile(first, true);
  });
  card.append(
    element("span", "episode-number", String(index + 1).padStart(2, "0")),
    (() => {
      const copy = element("span", "episode-copy");
      copy.append(element("strong", "", episode.id), element("small", "", presentation.detail));
      return copy;
    })(),
    element("span", "episode-state", presentation.label),
  );
  return card;
}

function renderProjectOverview() {
  const model = projectOverviewModel(state.visibleFiles, state.status);
  const [statusLabel] = creatorStatus(state.status?.lifecycle, projectRecovery(state.status));
  $("projectTitle").textContent = model.title;
  $("overviewStats").replaceChildren(
    overviewStat(model.episodes.length, "分集"),
    overviewStat(model.documents, "創作文件"),
    overviewStat(model.media.length, "已有媒體"),
    overviewStat(statusLabel, "當前狀態"),
  );
  $("episodeHint").textContent = model.episodes.length ? `${model.episodes.length} 集可瀏覽` : "尚未建立分集";
  $("episodeStrip").replaceChildren(
    ...(model.episodes.length
      ? model.episodes.slice(0, 6).map(episodeCard)
      : [element("p", "empty-copy", "項目級內容已就緒，分集建立後會顯示在這裏。")]),
  );
  const media = model.media.slice(0, 6);
  $("mediaShowcase").hidden = media.length === 0;
  $("mediaGallery").replaceChildren(...media.map(mediaCard));
  const screenplay = state.visibleFiles.find((file) => /(?:^|\/)(?:screenplay|劇本)\.md$/i.test(file.path));
  $("openScreenplay").disabled = !screenplay;
  $("openScreenplay").onclick = screenplay ? () => openFile(screenplay, true) : null;
}

function navigationItem(file) {
  const section = creatorSection(file.path);
  const meta = CONTENT_META[section] || CONTENT_META.project;
  const item = button("", "content-link", () => openFile(file, true));
  item.classList.toggle("active", state.selected?.path === file.path);
  if (state.selected?.path === file.path) item.setAttribute("aria-current", "true");
  const icon = iconElement(file.type === "media" ? "media" : section, "icon content-link-icon");
  const copy = element("span", "content-link-copy");
  copy.append(element("strong", "", fileLabel(file.path)), element("small", "", file.type === "media" ? "畫面預覽" : meta.label));
  item.append(icon, copy);
  return item;
}

function orderedForReading(files) {
  return [...files].sort((left, right) => {
    const rank = SECTION_ORDER.indexOf(creatorSection(left.path)) - SECTION_ORDER.indexOf(creatorSection(right.path));
    if (rank !== 0) return rank;
    return fileLabel(left.path).localeCompare(fileLabel(right.path), "zh-Hans-CN");
  });
}

function navigationGroup(title, files, groupKey, forceExpanded = false) {
  const group = element("section", "content-nav-group");
  const expanded = forceExpanded || state.expandedGroups.has(groupKey);
  const heading = button("", "content-nav-group-toggle", () => {
    // While searching, every group is force-expanded. Toggle the stored state to
    // match what the creator sees, so clearing the search cannot collapse the
    // group they just opened — or the one holding the open document.
    if (state.expandedGroups.has(groupKey)) state.expandedGroups.delete(groupKey);
    else state.expandedGroups.add(groupKey);
    renderContentList();
    // renderContentList replaces this button, so focus would fall to <body>.
    const restored = $("contentList")?.querySelector(`[data-group-key="${cssEscape(groupKey)}"]`);
    if (restored) restored.focus();
  });
  heading.dataset.groupKey = groupKey;
  heading.setAttribute("aria-expanded", String(expanded));
  heading.append(
    iconElement("chevron", "icon content-nav-group-chevron"),
    element("strong", "", title),
    element("span", "content-nav-group-count", `${files.length} 項`),
  );
  const list = element("div", "content-link-list");
  list.hidden = !expanded;
  for (const file of orderedForReading(files)) list.append(navigationItem(file));
  group.append(heading, list);
  return group;
}

function renderContentList() {
  const host = $("contentList");
  const term = $("search").value.trim().toLowerCase();
  const files = state.visibleFiles.filter((file) => `${fileLabel(file.path)} ${episodeName(file.path)}`.toLowerCase().includes(term));
  const groups = [];
  const projectFiles = files.filter((file) => !episodeName(file.path) && creatorSection(file.path) !== "analysis");
  const analysisFiles = files.filter((file) => creatorSection(file.path) === "analysis");
  if (projectFiles.length) groups.push(navigationGroup("全劇", projectFiles, "project", Boolean(term)));
  // Collapsed unless the creator opens it or is searching: on a full-length novel
  // this is twenty-odd files, and none of them is what someone came here to read.
  if (analysisFiles.length) {
    groups.push(navigationGroup(`原著分析（${analysisFiles.length}）`, analysisFiles, "analysis", Boolean(term)));
  }
  for (const episode of collectEpisodes(files)) {
    groups.push(navigationGroup(episode.id, episode.files, `episode:${episode.id}`, Boolean(term)));
  }
  if (!groups.length && term) groups.push(element("p", "empty-copy", "沒有找到相關內容。"));
  host.replaceChildren(...groups);
}

function scrollBehavior() {
  return typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth";
}

function focusDocument() {
  $("documentPane").scrollIntoView({ behavior: scrollBehavior(), block: "start" });
}

function renderTaskSummary() {
  const host = $("taskSummary");
  const [label] = creatorStatus(state.status?.lifecycle, projectRecovery(state.status));
  host.replaceChildren();
  host.hidden = !["需要修改", "需要更新", "待你確認"].includes(label);
  if (host.hidden) return;
  const title = label === "待你確認" ? "有新版內容待確認" : label === "需要更新" ? "內容需要更新" : "當前內容需要修改";
  const description = label === "待你確認" ? "請確認是否採用當前版本。" : label === "需要更新" ? "請重新整理受影響的內容。" : "請處理當前版本中的問題。";
  host.append(element("h2", "", title), element("p", "", description));
}

function renderExportSummary() {
  const host = $("exportSummary");
  const [label] = creatorStatus(state.status?.lifecycle, projectRecovery(state.status));
  const scope = episodeName(state.selected?.path) || collectEpisodes(state.visibleFiles)[0]?.id || "當前短劇";
  host.replaceChildren();
  host.hidden = label !== "可以導出";
  if (host.hidden) return;
  host.append(
    element("h2", "", `${scope} 可以導出`),
    button("複製導出指令", "primary", () => copyExportRequest("完整製作資料", scope)),
  );
}

function updateAssistRow() {
  const visible = [$("taskSummary"), $("exportSummary")].filter((node) => !node.hidden).length;
  $("assistRow").hidden = visible === 0;
  $("assistRow").classList.toggle("single", visible === 1);
}

async function copyExportRequest(requestName, scope) {
  const request = `請導出 ${scope} 的${requestName}。`;
  try {
    await navigator.clipboard.writeText(request);
    showNotice(`已複製：${request}`, "success");
  } catch (_error) {
    showNotice(`請複製這句話發送給創作助手：${request}`, "warning");
  }
}

function renderWorkspace() {
  renderProjectSummary();
  renderProjectOverview();
  renderContentList();
  renderTaskSummary();
  renderExportSummary();
  updateAssistRow();
}

function appendInlineText(node, text) {
  const tokens = text.split(/(`[^`]+`|\*\*[^*]+\*\*)/g).filter(Boolean);
  for (const token of tokens) {
    if (token.startsWith("`") && token.endsWith("`")) node.append(element("code", "", token.slice(1, -1)));
    else if (token.startsWith("**") && token.endsWith("**")) node.append(element("strong", "", token.slice(2, -2)));
    else node.append(document.createTextNode(token));
  }
}

function renderMarkdown(content) {
  const fragment = document.createDocumentFragment();
  // `list` holds the open <ul>/<ol>; `listKind` tracks which, so a bullet block
  // followed by a numbered block does not get merged into one list.
  let list = null;
  let listKind = null;
  // A generated prompt is meant to be selected and copied as one block, so a
  // fenced run is captured verbatim instead of being re-parsed as Markdown.
  let fence = null;
  // Consecutive `>` lines are one blockquote in Markdown, and a copyable prompt
  // is written that way on purpose: a MiniMax H3 reference body is six lines
  // that go into one request. Rendering each line as its own bordered box made
  // one prompt look like six separate ones, and creators asked which to copy.
  let quoteNode = null;
  // 劇本 format sanctions Markdown comments for creator notes, so a document
  // legitimately opens with several lines of them. Rendering those as body text
  // put the author's private notes at the top of the one pane where they read
  // the screenplay. `comment` holds the lines of an open block: closed, they are
  // dropped; unterminated, they are rendered verbatim, because the same rule
  // says unrecognised Markdown is preserved rather than quietly "fixed".
  let comment = null;
  const closeList = () => { list = null; listKind = null; };
  const closeQuote = () => { quoteNode = null; };
  const paragraph = (text) => {
    const node = element("p");
    appendInlineText(node, text);
    fragment.append(node);
  };
  for (let line of content.split("\n")) {
    if (fence !== null) {
      if (/^\s*```/.test(line)) {
        const pre = element("pre", "code-block");
        pre.append(element("code", "", fence.join("\n")));
        fragment.append(pre);
        fence = null;
      } else {
        fence.push(line);
      }
      continue;
    }
    // Before the fence test: a ``` line inside a comment is commented out, and
    // letting it open a fence would render the hidden sample as a code block.
    if (comment !== null) {
      const closeAt = line.indexOf("-->");
      if (closeAt === -1) { comment.push(line); continue; }
      comment = null;
      // Text after the terminator is body text in both Markdown and HTML.
      line = line.slice(closeAt + 3);
      if (!line.trim()) { closeQuote(); continue; }
    }
    if (/^\s*```/.test(line)) { closeList(); closeQuote(); fence = []; continue; }
    // Strip closed comments where they sit, so `正文 <!-- 注 -->` keeps its text.
    // One pass is not enough: removing the inner comment of `<!<!-- x -->-- y -->`
    // joins its neighbours back into a new `<!--`, so repeat until stable.
    let stripped = line;
    for (let previous = null; previous !== stripped; ) {
      previous = stripped;
      stripped = stripped.replace(/<!--[\s\S]*?-->/g, "");
    }
    const openAt = stripped.indexOf("<!--");
    if (openAt !== -1) {
      closeList();
      closeQuote();
      const before = stripped.slice(0, openAt);
      if (before.trim()) paragraph(before);
      // Only the part that is actually still open — keeping the whole original
      // line would re-emit the prefix already rendered above if the block never
      // closes.
      comment = [stripped.slice(openAt)];
      continue;
    }
    if (stripped !== line) {
      if (!stripped.trim()) { closeQuote(); continue; }
      line = stripped;
    }
    const heading = /^(#{1,4})\s+(.+)$/.exec(line);
    if (heading) {
      closeList();
      closeQuote();
      const node = element(`h${heading[1].length}`);
      appendInlineText(node, heading[2]);
      fragment.append(node);
      continue;
    }
    const bullet = /^[-*]\s+(.+)$/.exec(line);
    const ordered = /^\d+[.)]\s+(.+)$/.exec(line);
    if (bullet || ordered) {
      closeQuote();
      const kind = bullet ? "ul" : "ol";
      if (!list || listKind !== kind) { list = element(kind); listKind = kind; fragment.append(list); }
      const node = element("li");
      appendInlineText(node, (bullet || ordered)[1]);
      list.append(node);
      continue;
    }
    closeList();
    if (!line.trim()) { closeQuote(); continue; }
    const quote = /^>\s?(.*)$/.exec(line);
    if (quote) {
      if (quoteNode) quoteNode.append(element("br"));
      else { quoteNode = element("blockquote"); fragment.append(quoteNode); }
      appendInlineText(quoteNode, quote[1]);
      continue;
    }
    closeQuote();
    const node = element("p");
    appendInlineText(node, line);
    fragment.append(node);
  }
  // An unterminated comment renders verbatim rather than eating the document.
  if (comment !== null) for (const line of comment) paragraph(line);
  // An unterminated fence still renders as a block rather than vanishing.
  if (fence !== null && fence.length) {
    const pre = element("pre", "code-block");
    pre.append(element("code", "", fence.join("\n")));
    fragment.append(pre);
  }
  return fragment;
}

function parseJsonLines(content) {
  return content.split("\n").map((line, index) => ({ line: index + 1, text: line.trim() })).filter((row) => row.text).map((row) => {
    try { return JSON.parse(row.text); }
    catch (error) { throw new Error(`第 ${row.line} 項內容無法讀取：${error.message}`); }
  });
}

// Preview must survive a half-written file: one truncated record from an
// interrupted agent run should not hide every valid record around it, because
// the creator has no other way to see the file.
function readJsonLines(content) {
  return content.split("\n").map((line, index) => ({ line: index + 1, text: line.trim() })).filter((row) => row.text).map((row) => {
    try { return { line: row.line, record: JSON.parse(row.text) }; }
    catch (error) { return { line: row.line, error: error.message, text: row.text }; }
  });
}

// A .jsonl file declares the upstream snapshots it references on a header
// record. That record is bookkeeping rather than one of the creator's items, so
// it stays out of the preview and out of the item numbering: "第 1 項" must be
// the first thing the creator actually wrote.
function isSourcesHeader(record) {
  return Boolean(record) && typeof record === "object" && !Array.isArray(record) &&
    record.record_type === "sources";
}

function previewRecords(content) {
  return readJsonLines(content).filter((row) => !isSourcesHeader(row.record));
}

function validateStructuredText(path, content) {
  if (/\.json$/i.test(path)) JSON.parse(content);
  else if (/\.jsonl$/i.test(path)) parseJsonLines(content);
}

function friendlyKey(key) {
  const labels = {
    id: "編號", name: "名稱", title: "標題", description: "說明", summary: "概要",
    character: "人物", character_id: "人物編號", location: "場景", location_id: "場景編號",
    dialogue: "臺詞", action: "動作", prompt: "生成文案", role: "作用", type: "類型",
    episode_id: "劇集", scene_id: "場次", shot_id: "鏡頭", beat_id: "劇情節拍",
    objective: "目標", conflict: "衝突", turn: "轉折", emotion: "情緒", relationship: "關係",
    costume: "服裝", prop: "道具", props: "道具", lighting: "光線", camera: "攝影",
    composition: "構圖", duration: "時長", start_boundary: "開始畫面", end_boundary: "結束畫面",
    boundary_role: "畫面位置", continuity_state: "連續性", notes: "備註", value: "內容",
  };
  const normalized = String(key).toLowerCase().replace(/-/g, "_");
  if (labels[normalized]) return labels[normalized];
  if (/[\u4e00-\u9fff]/.test(String(key))) return String(key).replace(/[_-]/g, " ");
  // An unknown key keeps its own name. Collapsing every unrecognized field to
  // one generic label makes all rows on a record read identically, so the
  // creator can no longer tell which value is the id and which is the source.
  return String(key).replace(/([a-z0-9])([A-Z])/g, "$1 $2").replace(/[_-]+/g, " ").trim() || "補充信息";
}

function appendStructuredValue(node, value) {
  if (Array.isArray(value)) {
    if (!value.length) { node.textContent = "—"; return; }
    const list = element("ul", "structured-list");
    for (const item of value) {
      const row = element("li");
      appendStructuredValue(row, item);
      list.append(row);
    }
    node.append(list);
    return;
  }
  if (value && typeof value === "object") {
    const entries = Object.entries(value);
    if (!entries.length) { node.textContent = "—"; return; }
    const list = element("dl", "structured-nested");
    for (const [key, child] of entries) {
      const term = element("dt", "", friendlyKey(key));
      const detail = element("dd");
      appendStructuredValue(detail, child);
      list.append(term, detail);
    }
    node.append(list);
    return;
  }
  node.textContent = value === null || value === "" ? "—" : String(value);
}

function structuredCard(value, index) {
  const card = element("article", "structured-card");
  const projected = creatorProjection(value);
  if (projected === undefined) {
    card.append(element("p", "", "暫無可展示內容"));
    return card;
  }
  if (projected === null || typeof projected !== "object") {
    card.append(element("p", "", String(projected)));
    return card;
  }
  if (index !== null) card.append(element("span", "record-number", `第 ${index + 1} 項`));
  const list = element("dl", "structured-fields");
  for (const [key, raw] of Object.entries(projected)) {
    const term = element("dt", "", friendlyKey(key));
    const detail = element("dd");
    appendStructuredValue(detail, raw);
    list.append(term, detail);
  }
  if (!list.childNodes.length) list.append(element("dt", "", "內容"), element("dd", "", "暫無可展示內容"));
  card.append(list);
  return card;
}

function renderPreview() {
  const preview = $("preview");
  const content = $("editor").value;
  const path = state.selected?.path || "";
  preview.replaceChildren();
  try {
    if (/\.md$/i.test(path)) preview.append(renderMarkdown(content));
    else if (/\.json$/i.test(path)) preview.append(structuredCard(JSON.parse(content), null));
    else if (/\.jsonl$/i.test(path)) {
      preview.append(...previewRecords(content).map((row, index) => (
        row.error
          ? element("div", "preview-warning", `第 ${row.line} 項內容還不完整，暫時無法展示。`)
          : structuredCard(row.record, index)
      )));
    }
    else preview.append(element("div", "plain-copy", content));
  } catch (error) {
    preview.append(element("div", "preview-warning", "這份內容還不完整，暫時無法展示。"));
  }
}

// The document pane is the whole screen. Holding its shape while the file
// loads keeps the page from collapsing to an empty column and back.
function showLoadingSkeleton() {
  const preview = $("preview");
  preview.classList.remove("empty-document");
  preview.classList.add("document-loading");
  const shell = element("div", "skeleton");
  shell.append(element("div", "skeleton-line skeleton-heading"));
  for (const width of ["92%", "78%", "88%", "64%", "84%", "72%"]) {
    const line = element("div", "skeleton-line");
    line.style.width = width;
    shell.append(line);
  }
  preview.replaceChildren(shell);
}

function clearLoadingSkeleton() {
  $("preview").classList.remove("document-loading");
}

function cleanupMedia() {
  const video = $("media").querySelector("video");
  if (video) { video.pause(); video.removeAttribute("src"); video.load(); }
  const audio = $("media").querySelector("audio");
  if (audio) { audio.pause(); audio.removeAttribute("src"); audio.load(); }
  const image = $("media").querySelector("img");
  if (image) image.removeAttribute("src");
  $("media").replaceChildren();
}

function scrollProgress(node) {
  const available = Math.max(0, node.scrollHeight - node.clientHeight);
  return available ? node.scrollTop / available : 0;
}

function restoreScrollProgress(node, progress) {
  const available = Math.max(0, node.scrollHeight - node.clientHeight);
  node.scrollTop = available * Math.max(0, Math.min(1, progress));
}

function setView(view) {
  const media = state.selected?.type === "media";
  const contentStage = document.querySelector(".content-stage");
  const previous = state.view === "edit" ? $("editor") : contentStage;
  const progress = media ? 0 : scrollProgress(previous);
  state.view = view;
  $("editor").hidden = media || view !== "edit";
  $("preview").hidden = media || view !== "preview";
  $("media").hidden = !media;
  $("editMode").setAttribute("aria-pressed", String(view === "edit"));
  $("editMode").textContent = view === "edit" ? "返回閱讀" : "修改正文";
  if (!media && view === "preview") renderPreview();
  if (!media) restoreScrollProgress(view === "edit" ? $("editor") : contentStage, progress);
}

function renderMedia(info) {
  cleanupMedia();
  const shell = element("div", "media-shell");
  const stage = element("div", "media-stage");
  const mediaNode = document.createElement(info.kind === "video" ? "video" : info.kind === "audio" ? "audio" : "img");
  mediaNode.src = info.contentUrl;
  mediaNode.setAttribute("aria-label", fileLabel(state.selected.path));
  if (info.kind === "video" || info.kind === "audio") {
    mediaNode.controls = true;
    mediaNode.preload = "metadata";
    if (info.kind === "video") mediaNode.playsInline = true;
  } else {
    mediaNode.alt = fileLabel(state.selected.path);
  }
  mediaNode.onerror = () => setMessage("媒體加載失敗或文件過大", "danger");
  stage.append(mediaNode);
  const facts = element("div", "media-facts");
  const labels = { image: "圖片預覽", video: "視頻預覽", audio: "聲音預覽" };
  facts.append(statusPill(info.lifecycle), element("span", "", labels[info.kind] || "媒體預覽"));
  shell.append(stage, facts);
  $("media").replaceChildren(shell);
  setMessage("媒體預覽已載入。", "success");
}

function warnLeave() {
  return !state.dirty || confirm("當前修改還沒有保存，確認放棄嗎？");
}

function setDirty(value) {
  state.dirty = value;
  $("save").disabled = state.projectSwitching || state.saving || !value || !creatorEditable(state.selected);
  $("save").textContent = state.saving ? "保存中…" : value ? "保存修改" : "已保存";
  document.title = `${value ? "● " : ""}短劇創作臺`;
  $("fileMeta").textContent = state.dirty ? "有未保存修改" : "";
}

async function openFile(file, scrollToContent = false) {
  if (!warnLeave()) return;
  const sequence = ++state.loadSequence;
  cleanupMedia();
  state.selected = file;
  state.expandedGroups.add(contentGroupKey(file));
  state.version = null;
  $("editor").value = "";
  $("editor").scrollTop = 0;
  document.querySelector(".content-stage").scrollTop = 0;
  $("editor").disabled = true;
  $("preview").classList.add("empty-document");
  $("preview").replaceChildren();
  $("filename").textContent = fileLabel(file.path);
  $("fileKind").textContent = [episodeName(file.path), CONTENT_META[creatorSection(file.path)]?.label].filter(Boolean).join(" · ") || "創作內容";
  $("editMode").disabled = true;
  setDirty(false);
  setMessage("正在載入…");
  setView("preview");
  showLoadingSkeleton();
  renderContentList();
  renderExportSummary();
  updateAssistRow();
  if (scrollToContent && matchMedia("(max-width: 860px)").matches) focusDocument();
  try {
    if (file.type === "media") {
      setView("preview");
      const info = await api(`/api/media?project=${encodeURIComponent(state.project)}&path=${encodeURIComponent(file.path)}`);
      if (sequence === state.loadSequence && state.selected?.path === file.path) {
        clearLoadingSkeleton();
        renderMedia(info);
      }
      return;
    }
    const data = await api(`/api/file?project=${encodeURIComponent(state.project)}&path=${encodeURIComponent(file.path)}`);
    if (sequence !== state.loadSequence || state.selected?.path !== file.path) return;
    state.version = data.version;
    $("editor").value = data.content;
    const editable = Boolean(data.writable && creatorEditable(file));
    $("editor").disabled = !editable;
    $("editMode").disabled = !editable;
    clearLoadingSkeleton();
    $("preview").classList.remove("empty-document");
    setView("preview");
    setMessage("內容已載入");
  } catch (error) {
    if (sequence !== state.loadSequence) return;
    state.view = "preview";
    $("editor").hidden = true;
    $("preview").hidden = false;
    $("media").hidden = true;
    $("editMode").disabled = true;
    $("editMode").setAttribute("aria-pressed", "false");
    $("editMode").textContent = "修改正文";
    clearLoadingSkeleton();
    $("preview").classList.add("empty-document");
    $("preview").replaceChildren(element("p", "preview-warning", "內容無法打開"));
    setMessage(friendlyFailure(error.message), "danger");
  }
}

async function selectProject(id, preferredPath = "") {
  if (!warnLeave()) { $("projects").value = state.project; return; }
  const previousProject = state.project;
  const sequence = ++state.projectLoadSequence;
  const controls = {
    contentListInert: $("contentList").inert,
    editorDisabled: $("editor").disabled,
    editModeDisabled: $("editMode").disabled,
  };
  let committed = false;
  state.projectSwitching = true;
  $("projects").disabled = true;
  $("contentList").inert = true;
  $("editor").disabled = true;
  $("editMode").disabled = true;
  $("documentPane").setAttribute("aria-busy", "true");
  setDirty(state.dirty);
  setMessage("正在切換項目…");
  clearNotice();
  try {
    const [tree, projectStatus] = await Promise.all([
      api(`/api/tree?project=${encodeURIComponent(id)}`),
      api(`/api/status?project=${encodeURIComponent(id)}`),
    ]);
    if (sequence !== state.projectLoadSequence) return;
    const files = flatten(tree.tree);
    cleanupMedia();
    ++state.loadSequence;
    committed = true;
    state.project = id;
    state.selected = null;
    state.expandedGroups.clear();
    state.version = null;
    state.dirty = false;
    state.files = files;
    state.visibleFiles = state.files.filter((file) => creatorSection(file.path));
    state.status = projectStatus;
    $("search").value = "";
    $("filename").textContent = "正在打開創作內容…";
    $("fileKind").textContent = "創作正文";
    $("preview").classList.add("empty-document");
    $("preview").replaceChildren(document.createTextNode("正在載入第一份創作內容…"));
    const selectedOption = $("projects").selectedOptions[0];
    if (selectedOption) selectedOption.textContent = creatorTitle(projectStatus.title);
    if (tree.warnings?.length) showNotice("部分內容暫時無法讀取，已展示其餘創作資料。", "warning");
    renderWorkspace();
    const initial = state.visibleFiles.find((file) => file.path === preferredPath) ||
      state.visibleFiles.find((file) => /(?:^|\/)(?:screenplay|劇本)\.md$/i.test(file.path)) ||
      state.visibleFiles.find((file) => file.path.toLowerCase() === "readme.md") ||
      state.visibleFiles[0];
    if (initial) {
      $("preview").classList.remove("empty-document");
      await openFile(initial);
    } else {
      $("filename").textContent = "暫無創作內容";
      $("editor").disabled = true;
      $("editMode").disabled = true;
      clearLoadingSkeleton();
      $("preview").replaceChildren();
      setMessage("項目中還沒有創作內容");
    }
  } catch (error) {
    if (sequence !== state.projectLoadSequence) return;
    if (!committed) {
      $("projects").value = previousProject || "";
      setMessage(previousProject ? "項目未切換" : "項目無法打開", "danger");
    }
    showNotice(friendlyFailure(error.message), "danger");
  } finally {
    if (sequence === state.projectLoadSequence) {
      state.projectSwitching = false;
      $("projects").disabled = false;
      $("contentList").inert = controls.contentListInert;
      $("documentPane").removeAttribute("aria-busy");
      if (!committed) {
        $("editor").disabled = controls.editorDisabled;
        $("editMode").disabled = controls.editModeDisabled;
      }
      setDirty(state.dirty);
    }
  }
}

async function save() {
  if (state.projectSwitching || !state.dirty || !state.selected || state.saving) return;
  const snapshot = { sequence: ++state.saveSequence, project: state.project, path: state.selected.path, version: state.version, content: $("editor").value };
  state.saving = true;
  setDirty(true);
  try {
    validateStructuredText(snapshot.path, snapshot.content);
    const result = await api(`/api/file?project=${encodeURIComponent(snapshot.project)}&path=${encodeURIComponent(snapshot.path)}`, {
      method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ content: snapshot.content, expectedVersion: snapshot.version }),
    });
    if (snapshot.sequence !== state.saveSequence || state.project !== snapshot.project || state.selected?.path !== snapshot.path) return;
    state.version = result.version;
    state.selected.size = new TextEncoder().encode(snapshot.content).length;
    setDirty(!savedContentIsCurrent(snapshot.content, $("editor").value));
    setMessage(`已保存 · ${new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}`, "success");
    try {
      const refreshed = await api(`/api/status?project=${encodeURIComponent(snapshot.project)}`);
      if (state.project !== snapshot.project) return;
      state.status = refreshed;
      renderWorkspace();
    } catch (_error) { setMessage(statusRefreshFailureMessage(), "warning"); }
  } catch (error) {
    if (
      snapshot.sequence === state.saveSequence &&
      state.project === snapshot.project &&
      state.selected?.path === snapshot.path
    ) setMessage(friendlyFailure(error.message), "danger");
  }
  finally { if (snapshot.sequence === state.saveSequence) { state.saving = false; setDirty(state.dirty); } }
}

async function boot() {
  try {
    await establishSession();
    const data = await api("/api/projects");
    if (!data || !Array.isArray(data.projects)) throw new Error("invalid dashboard response");
    const options = data.projects.map((project) => {
      const option = element("option", "", project.title || "未命名短劇");
      option.value = project.id;
      return option;
    });
    $("projects").replaceChildren(...options);
    if (data.projects.length) await selectProject(data.projects[0].id);
    else showNotice("還沒有發現可打開的短劇項目。", "warning");
  } catch (error) { showNotice(friendlyFailure(error.message), "danger"); }
}

function start() {
  $("projects").onchange = (event) => selectProject(event.target.value);
  $("search").oninput = renderContentList;
  $("editor").oninput = () => setDirty(true);
  $("save").onclick = save;
  $("editMode").onclick = () => setView(state.view === "edit" ? "preview" : "edit");
  document.querySelector(".brand").onclick = (event) => {
    event.preventDefault();
    scrollTo({ top: 0, behavior: scrollBehavior() });
    $("mainContent").focus({ preventScroll: true });
  };
  addEventListener("beforeunload", (event) => { if (state.dirty) { event.preventDefault(); event.returnValue = ""; } });
  addEventListener("pagehide", cleanupMedia);
  addEventListener("keydown", (event) => {
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "s") { event.preventDefault(); save(); }
  });
  boot();
}

if (typeof document !== "undefined") start();
if (typeof module !== "undefined" && module.exports) {
  module.exports = {
    collectEpisodes,
    creatorProjection,
    creatorSection,
    creatorStatus,
    creatorEditable,
    creatorTitle,
    episodePresentation,
    formatBytes,
    friendlyFailure,
    friendlyKey,
    mediaKind,
    orderedForReading,
    previewRecords,
    projectOverviewModel,
    readJsonLines,
    renderMarkdown,
    savedContentIsCurrent,
    statusRefreshFailureMessage,
  };
}
