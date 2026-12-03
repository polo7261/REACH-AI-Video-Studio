import copy, json, re, subprocess, sys, tempfile, unittest
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import blocking
from blocking import PlanError, validate, render, crop, describe, build_prompts, cell, screen_pos, facing_words


def cam(x, y, angle, fov=60):
    return {'x': x, 'y': y, 'angle': angle, 'fov_deg': fov}


class ValidateTests(unittest.TestCase):
    def setUp(self):
        self.p = json.loads((ROOT / 'examples/plan.json').read_text(encoding='utf-8'))

    def test_valid(self):
        self.assertTrue(validate(self.p))

    def test_obstacle(self):
        k = self.p['characters'][0]['keys']
        k[0]['y'] = k[1]['y'] = .5
        with self.assertRaises(PlanError):
            validate(self.p)

    def test_time(self):
        self.p['characters'][0]['keys'][-1]['t'] = 5
        with self.assertRaises(PlanError):
            validate(self.p)

    def test_color(self):
        self.p['characters'][0]['color'] = '#22C55E'  # 0.2.0 舊色碼不再接受
        with self.assertRaises(PlanError):
            validate(self.p)

    def test_duplicate_landmark(self):
        self.p['landmarks'].append(dict(self.p['landmarks'][0]))
        with self.assertRaises(PlanError):
            validate(self.p)

    def test_validation_survives_python_O(self):
        bad = copy.deepcopy(self.p)
        bad['characters'][0]['color'] = '#000000'
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'bad.json'
            f.write_text(json.dumps(bad), encoding='utf-8')
            r = subprocess.run([sys.executable, '-O', str(ROOT / 'scripts/blocking.py'), 'validate', str(f)],
                               capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn('FAIL', r.stderr)


class DescribeTests(unittest.TestCase):
    def test_cell(self):
        self.assertEqual(cell(0, 0), 'A1')
        self.assertEqual(cell(0.999, 0.999), 'H8')
        self.assertEqual(cell(0.5, 0.25), 'E3')

    def test_screen_side_camera_facing_up(self):
        c = cam(0.5, 0.9, 270)  # 攝影機在下方朝上拍
        self.assertTrue(screen_pos({'x': 0.3, 'y': 0.5}, c).startswith('畫面左側'))
        self.assertTrue(screen_pos({'x': 0.7, 'y': 0.5}, c).startswith('畫面右側'))
        self.assertTrue(screen_pos({'x': 0.5, 'y': 0.5}, c).startswith('畫面中央'))
        self.assertIn('鏡頭後方', screen_pos({'x': 0.5, 'y': 0.95}, c))

    def test_facing(self):
        c = cam(0.5, 0.9, 270)
        self.assertEqual(facing_words({'x': .5, 'y': .5, 'angle': 90}, c), '面向鏡頭')
        self.assertEqual(facing_words({'x': .5, 'y': .5, 'angle': 270}, c), '背對鏡頭')
        self.assertEqual(facing_words({'x': .5, 'y': .5, 'angle': 0}, c), '側身朝畫面右方')

    def test_prompt_has_no_raw_numbers_or_hex(self):
        p = json.loads((ROOT / 'examples/plan.json').read_text(encoding='utf-8'))
        text = '\n'.join(describe(p)) + '\n'.join(build_prompts(p))
        self.assertNotRegex(text, r'#[0-9A-Fa-f]{6}')
        self.assertNotRegex(text, r'0\.\d{2,}')   # 不出現歸一化座標
        self.assertNotRegex(text, r'\d+°')        # 不出現角度數字
        self.assertIn('抵達出口', text)
        self.assertIn('轉身', text)
        self.assertIn('於 3 秒時停下回頭看向男主', text)

    def test_mode_a_and_b(self):
        p = json.loads((ROOT / 'examples/plan.json').read_text(encoding='utf-8'))
        a, b = build_prompts(p)
        self.assertIn('A 模式', a)
        self.assertIn('B 模式', b)
        self.assertIn('不送入影片模型', b)
        for t in (a, b):
            self.assertIn('不得出現任何線條', t)


class RenderTests(unittest.TestCase):
    def test_render_outputs(self):
        p = json.loads((ROOT / 'examples/plan.json').read_text(encoding='utf-8'))
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            Image.new('RGB', (900, 900), 'white').save(d / 'grid.png')
            crop(d / 'grid.png', d / 'top.png')
            with Image.open(d / 'top.png') as im:
                self.assertEqual(im.size, (300, 300))
            render(p, d / 'top.png', d / 'out')
            for name in ['clean.png', 'positions.png', 'trajectory.png', 'camera.png',
                         'positions.svg', 'trajectory.svg', 'camera.svg',
                         'video-prompt-A.txt', 'video-prompt-B.txt', 'waypoints.md', 'plan.json']:
                self.assertTrue((d / 'out' / name).exists(), name)
            # 乾淨底圖與輸入一致（未被修改）
            self.assertEqual(Image.open(d / 'out/clean.png').tobytes(), Image.open(d / 'top.png').tobytes())
            # 圖例與文字標籤不含色碼
            svg = (d / 'out/trajectory.svg').read_text(encoding='utf-8')
            labels = re.findall(r'<text[^>]*>([^<]*)</text>', svg)
            self.assertTrue(labels)
            self.assertFalse(any(re.search(r'#[0-9A-Fa-f]{6}', t) for t in labels))

    def test_source_image_untouched(self):
        p = json.loads((ROOT / 'examples/plan.json').read_text(encoding='utf-8'))
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            Image.new('RGB', (400, 400), 'gray').save(d / 'top.png')
            before = (d / 'top.png').read_bytes()
            render(p, d / 'top.png', d / 'out')
            self.assertEqual((d / 'top.png').read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
