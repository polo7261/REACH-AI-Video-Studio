"""Minimal JSON Schema 2020-12 validator（M1 所需子集）。

自包含（不依賴外部 jsonschema 套件），支援 `schemas/production-package/1.json` 用到的
關鍵字：type、properties、additionalProperties、required、items、enum、const、
pattern、minLength/maxLength、minItems/maxItems、minimum/maximum、$ref/$defs、
oneOf/anyOf。核心安全目的：`additionalProperties: false`（Schema 注入）與字串長度上限。
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "schemas" / "production-package" / "1.json"


class ValidationError(Exception):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors[:20]))
        self.errors = errors


def load_schema(path: Path | None = None) -> dict:
    return json.loads((path or SCHEMA_PATH).read_text(encoding="utf-8"))


class Validator:
    def __init__(self, schema: dict, base_dir: Path | None = None):
        self.root = schema
        self.defs = schema.get("$defs") or schema.get("definitions") or {}
        self.base_dir = Path(base_dir) if base_dir else SCHEMA_PATH.parent
        self._doc_cache: dict = {}

    def errors_for(self, inst: Any, subschema: dict) -> list[str]:
        """M3-r1 M3-02：對單一子 schema 驗證，回錯誤清單（不 raise）。"""
        errors: list[str] = []
        self._check(inst, subschema, "#", errors)
        return errors

    def _sibling(self, fname: str) -> dict:
        if fname not in self._doc_cache:
            self._doc_cache[fname] = json.loads(
                (self.base_dir / fname).resolve().read_text(encoding="utf-8"))
        return self._doc_cache[fname]

    def validate(self, instance: Any) -> None:
        errors: list[str] = []
        self._check(instance, self.root, "#", errors)
        if errors:
            raise ValidationError(errors)

    def _matches(self, inst: Any, schema: Any) -> bool:
        errors: list[str] = []
        self._check(inst, schema, "#", errors)
        return not errors

    def _resolve(self, ref: str) -> Any:
        if ref == "#":
            return self.root
        if ref.startswith("#/$defs/"):
            key = ref[len("#/$defs/"):].split("/")[0]
            return self.defs.get(key, {})
        # M3-r1 M3-02：相對（跨檔）引用，如 "../production-package/1.json#/$defs/shot"
        if "#" in ref:
            fname, frag = ref.split("#", 1)
            if fname:
                doc = self._sibling(fname)
                if frag.startswith("/$defs/"):
                    key = frag[len("/$defs/"):].split("/")[0]
                    return doc.get("$defs", {}).get(key, {})
        return {}

    def _check(self, inst: Any, schema: Any, path: str, errors: list[str]) -> None:
        if isinstance(schema, bool):
            if not schema:
                errors.append(f"{path}: schema=false 拒絕")
            return
        if not isinstance(schema, dict):
            return
        ref = schema.get("$ref")
        if ref:
            self._check(inst, self._resolve(ref), path, errors)
            # 2020-12：$ref 姊妹關鍵字仍須套用（我們只在 $ref 旁掛少量關鍵字，安全起見照跑）。
            # 避免重複跑 $ref 時又被 return 掉，故不在此 return，繼續下方通用檢查（除再跑 ref）。
        if "$ref" not in schema:
            t = schema.get("type")
            if t and not self._type_ok(inst, t):
                errors.append(f"{path}: 型別不符（期望 {t}）")
                return
            if "enum" in schema and inst not in schema["enum"]:
                errors.append(f"{path}: 不在 enum 中")
                return
            if "const" in schema and inst != schema["const"]:
                errors.append(f"{path}: 不等於 const")
                return
            if "oneOf" in schema:
                n = sum(1 for s in schema["oneOf"] if self._matches(inst, s))
                if n != 1:
                    errors.append(f"{path}: oneOf 需恰好符合 1 個（實際 {n}）")
                    return
            if "anyOf" in schema and not any(self._matches(inst, s) for s in schema["anyOf"]):
                errors.append(f"{path}: 無 anyOf 符合")
                return
        # 字串
        if isinstance(inst, str):
            if "minLength" in schema and len(inst) < schema["minLength"]:
                errors.append(f"{path}: 字串過短")
            if "maxLength" in schema and len(inst) > schema["maxLength"]:
                errors.append(f"{path}: 字串過長")
            if "pattern" in schema and not re.fullmatch(schema["pattern"], inst):
                errors.append(f"{path}: 不符 pattern")
        # 數值
        if isinstance(inst, (int, float)) and not isinstance(inst, bool):
            if "minimum" in schema and inst < schema["minimum"]:
                errors.append(f"{path}: 低於 minimum")
            if "maximum" in schema and inst > schema["maximum"]:
                errors.append(f"{path}: 高於 maximum")
        # 陣列
        if isinstance(inst, list):
            if "minItems" in schema and len(inst) < schema["minItems"]:
                errors.append(f"{path}: 項目過少")
            if "maxItems" in schema and len(inst) > schema["maxItems"]:
                errors.append(f"{path}: 項目過多")
            items = schema.get("items")
            if isinstance(items, dict):
                for i, item in enumerate(inst):
                    self._check(item, items, f"{path}/{i}", errors)
            elif isinstance(items, list):
                for i, item in enumerate(inst):
                    if i < len(items):
                        self._check(item, items[i], f"{path}/{i}", errors)
        # 物件
        if isinstance(inst, dict):
            props = schema.get("properties") or {}
            for k, v in inst.items():
                if k in props:
                    self._check(v, props[k], f"{path}/{k}", errors)
                elif schema.get("additionalProperties") is False:
                    errors.append(f"{path}/{k}: additionalProperties=false 不允許")
                elif isinstance(schema.get("additionalProperties"), dict):
                    self._check(v, schema["additionalProperties"], f"{path}/{k}", errors)
            for k in schema.get("required") or []:
                if k not in inst:
                    errors.append(f"{path}: 缺 required {k}")

    @staticmethod
    def _type_ok(inst: Any, t: Any) -> bool:
        if isinstance(t, list):
            return any(Validator._type_ok(inst, x) for x in t)
        if t == "string":
            return isinstance(inst, str)
        if t == "integer":
            return isinstance(inst, int) and not isinstance(inst, bool)
        if t == "number":
            return isinstance(inst, (int, float)) and not isinstance(inst, bool)
        if t == "boolean":
            return isinstance(inst, bool)
        if t == "array":
            return isinstance(inst, list)
        if t == "object":
            return isinstance(inst, dict)
        if t == "null":
            return inst is None
        return True


def validate(data: Any, schema: dict | None = None) -> None:
    """以 Production Package schema 驗證；失敗 raise ValidationError(errors)。"""
    Validator(schema or load_schema()).validate(data)
