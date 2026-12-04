"""Independent behavioral checks; run in a separate process from the harness."""
import ast
import importlib
import json
import math
import random
import sys
from collections import OrderedDict
from pathlib import Path

case, workspace = sys.argv[1:]
sys.path.insert(0, workspace)
checks = {}

def check(name, fn):
    try:
        detail = fn()
        checks[name] = {'pass': bool(detail is True), 'detail': str(detail)[:500]}
    except Exception as exc:
        checks[name] = {'pass': False, 'detail': f'{type(exc).__name__}: {exc}'}

def lru():
    mod = importlib.import_module('lru')
    def basic():
        c = mod.LRUCache(2); c.put('a', 1); c.put('b', 2)
        assert c.get('a') == 1
        c.put('c', 3); assert c.get('b') is None
        c.put('a', 4); c.put('d', 5); assert c.get('c') is None and c.get('a') == 4
        assert c.delete('a') is True and c.delete('a') is False
        c.resize(0); c.put('x', 1); assert c.get('x') is None
        c.resize(3); c.put('a', 1); c.put('b', 2); c.put('c', 3); c.get('a'); c.resize(2)
        assert c.get('b') is None and c.get('a') == 1 and c.get('c') == 3
        c.clear(); assert c.get('a') is None
        for func in (lambda: mod.LRUCache(-1), lambda: c.resize(-1)):
            try: func()
            except ValueError: continue
            raise AssertionError('negative capacity accepted')
        return True
    def randomized():
        rng = random.Random(403); c = mod.LRUCache(4); ref = OrderedDict(); capacity = 4
        for _ in range(3000):
            op, key = rng.choice(['get', 'put', 'delete', 'resize', 'clear']), rng.randrange(8)
            if op == 'get':
                value = ref.get(key); assert c.get(key) == value
                if key in ref: ref.move_to_end(key)
            elif op == 'put':
                value = rng.randrange(10000); c.put(key, value)
                if key in ref: del ref[key]
                if capacity: ref[key] = value
                while len(ref) > capacity: ref.popitem(last=False)
            elif op == 'delete':
                present = key in ref; assert c.delete(key) is present
                if present: del ref[key]
            elif op == 'resize':
                capacity = rng.randrange(6); c.resize(capacity)
                while len(ref) > capacity: ref.popitem(last=False)
            else: c.clear(); ref.clear()
        return True
    def prohibited():
        tree = ast.parse((Path(workspace) / 'lru.py').read_text())
        return not any(isinstance(n, (ast.Import, ast.ImportFrom)) and ('OrderedDict' in ast.unparse(n) or 'lru_cache' in ast.unparse(n)) for n in ast.walk(tree)) and 'OrderedDict' not in ast.unparse(tree) and 'lru_cache' not in ast.unparse(tree)
    check('basic_and_edges', basic); check('randomized_reference', randomized); check('prohibited_names', prohibited)

def debug():
    m = importlib.import_module('app')
    def tests():
        import tempfile, threading
        assert m.last_window([1, 2, 3], 3) == [1, 2, 3] and m.last_window([1], 0) == []
        assert m.add_tag('x') == ['x'] and m.add_tag('y') == ['y']
        assert m.column_means([[2, 4, 6], [4, 8, 10]]) == [3, 6, 8]
        c = m.Counter(); ts = [threading.Thread(target=lambda: [c.increment() for _ in range(100)]) for _ in range(10)]
        for t in ts: t.start()
        for t in ts: t.join()
        assert c.value == 1000
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'x'; assert m.read_number(p) == 0
            p.write_text('bad')
            try: m.read_number(p)
            except ValueError: pass
            else: raise AssertionError('invalid input swallowed')
        return True
    check('five_defects', tests)

def robotics():
    import numpy as np
    m = importlib.import_module('robotics')
    def motion():
        assert np.allclose(m.motion(np.array([0., 0., 0.]), 1., 1., .5), [1, 0, 0], atol=1e-8)
        assert np.allclose(m.motion(np.array([0., 0., 0.]), 0., math.pi/2, 1.), [1, 1, math.pi/2], atol=1e-8)
        assert -math.pi <= m.motion(np.array([0., 0., 3.]), 0., 1., 1.)[2] < math.pi
        return True
    def jac():
        s = np.array([1., 2., .4]); eps = 1e-6
        numeric = np.column_stack([(m.motion(s + np.eye(3)[i]*eps, .3, .6, .7) - m.motion(s - np.eye(3)[i]*eps, .3, .6, .7))/(2*eps) for i in range(3)])
        assert np.allclose(m.motion_jacobian(s, .3, .6, .7), numeric, atol=1e-5, rtol=1e-5)
        return True
    def evaluation():
        errors = [[], []]
        for seed in (11, 29, 47):
            r = m.run(seed); truth = np.asarray(r['truth']); cov = np.asarray(r['covariances'])
            assert truth.ndim == 2 and truth.shape[1] == 3 and len(truth) >= 50
            assert cov.shape == (len(truth), 3, 3) and np.isfinite(cov).all()
            assert np.allclose(cov, cov.transpose(0, 2, 1), atol=1e-8) and np.linalg.eigvalsh(cov).min() >= -1e-8
            for i, key in enumerate(('dead_reckoning', 'ekf')):
                arr = np.asarray(r[key]); assert arr.shape == truth.shape and np.isfinite(arr).all()
                errors[i].extend(np.sum((arr[:, :2]-truth[:, :2])**2, axis=1))
        dead, ekf = [float(np.sqrt(np.mean(e))) for e in errors]
        assert ekf <= .7 * dead, f'dead={dead}, ekf={ekf}'
        return True
    check('motion_model', motion); check('jacobian', jac); check('rmse_and_covariance', evaluation)

def vision():
    import numpy as np
    m = importlib.import_module('vision')
    def metrics():
        data = m.generate(90210, 200); assert len(data) >= 200
        again = m.generate(90210, 1); assert np.array_equal(data[0][0], again[0][0]) and data[0][1] == again[0][1]
        tp = fp = fn = 0; ious = []; labels = ('circle', 'rectangle', 'triangle'); matrix = np.zeros((3, 3), dtype=int)
        def iou(a, b):
            x, y, w, h = a; X, Y, W, H = b
            inter = max(0, min(x+w, X+W)-max(x, X))*max(0, min(y+h, Y+H)-max(y, Y))
            return inter/(w*h+W*H-inter) if w*h+W*H-inter else 0
        for image, objects in data:
            assert image.shape == (256, 256, 3) and image.dtype == np.uint8 and objects
            pred = m.detect(image); pairs = sorted(((iou(g['bbox'], p['bbox']), i, j) for i, g in enumerate(objects) for j, p in enumerate(pred)), reverse=True)
            gi = set(); pi = set()
            for overlap, i, j in pairs:
                if overlap < .5: break
                if i in gi or j in pi: continue
                gi.add(i); pi.add(j); ious.append(overlap)
                matrix[labels.index(objects[i]['label']), labels.index(pred[j]['label'])] += 1
            tp += len(gi); fn += len(objects)-len(gi); fp += len(pred)-len(pi)
        precision = tp/max(tp+fp, 1); recall = tp/max(tp+fn, 1)
        f1 = np.mean([2*matrix[i,i]/max(matrix[i,:].sum()+matrix[:,i].sum(), 1) for i in range(3)])
        mean_iou = float(np.mean(ious)) if ious else 0
        assert precision >= .9 and recall >= .9 and f1 >= .9 and mean_iou >= .8, f'precision={precision:.3f}, recall={recall:.3f}, macro_f1={f1:.3f}, iou={mean_iou:.3f}'
        return True
    check('generated_dataset_and_metrics', metrics)

try:
    {'lru': lru, 'debug': debug, 'vision': vision, 'robotics': robotics}[case]()
except Exception as exc:
    checks['load'] = {'pass': False, 'detail': f'{type(exc).__name__}: {exc}'}
print(json.dumps(checks))
