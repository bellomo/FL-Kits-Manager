"""Cutting the garment out of a product photo: the U2-Net silhouette (run with onnxruntime, the same steps as rembg),
refined with the coloured bands it drops and with its holes filled; GrabCut when the model is not there. Then the
check of the silhouette and the white balance of photos on a neutral backdrop."""

import numpy as np
import pytest
from PIL import Image

from flkm.photokit import cutout


def tshape(h=400, w=400):
    """a boolean T-shirt-like mask: body and two sleeves, symmetric"""
    m = np.zeros((h, w), bool)
    m[60:360, 130:270] = True  # body
    m[60:140, 60:340] = True  # sleeves
    return m


def paint(mask, fg=(200, 30, 30), bg=(230, 230, 230)):
    a = np.empty(mask.shape + (3,), np.uint8)
    a[:] = bg
    a[mask] = fg
    return a


class FakeInput:
    name = "input.1"


class FakeSession:
    """answers like onnxruntime's InferenceSession of u2net.onnx: 7 maps 1x1x320x320, the first is the one used;
    `shape`: where the map is high, a boolean 320x320 array"""

    def __init__(self, shape, low=-3.0, high=5.0):
        self.shape, self.low, self.high, self.fed = shape, low, high, None

    def get_inputs(self):
        return [FakeInput()]

    def run(self, outputs, feed):
        assert outputs is None
        self.fed = feed
        pred = np.where(self.shape, self.high, self.low).astype(np.float32)[None, None]
        return [pred] + [np.zeros_like(pred)] * 6


def test_u2net_mask_feeds_the_photo_like_rembg_and_scales_the_answer_back():
    m = tshape()
    img = Image.fromarray(paint(m))
    small = np.array(Image.fromarray(tshape()).resize((320, 320), Image.NEAREST))
    session = FakeSession(small)
    mask = cutout.u2net_mask(img, session)
    fed = session.fed["input.1"]
    assert fed.shape == (1, 3, 320, 320) and fed.dtype == np.float32
    # rembg: RGB / the brightest value, then ImageNet mean and std per channel
    rgb = np.array(img.resize((320, 320), Image.LANCZOS)).astype(float)
    rgb /= rgb.max()
    expected_r = (rgb[..., 0] - 0.485) / 0.229
    assert np.allclose(fed[0, 0], expected_r, atol=1e-5)
    assert mask.shape == m.shape and mask.dtype == bool
    assert (mask == m).mean() > 0.99  # the silhouette, back at the photo's size


def test_u2net_mask_of_a_flat_answer_is_empty():
    session = FakeSession(np.zeros((320, 320), bool), low=1.0)
    assert not cutout.u2net_mask(Image.new("RGB", (50, 40), "white"), session).any()


def test_refine_recovers_a_band_of_a_distinct_colour():
    full = tshape()
    rgb = paint(full)
    cut = full.copy()
    cut[60:140, 300:340] = False  # the model missed the end of a sleeve (a coloured band)
    out = cutout.refine(cut, rgb)
    assert out[100, 320] and not out[10, 10]


def test_refine_ignores_far_away_blobs_and_large_shadows():
    m = tshape()
    rgb = paint(m)
    rgb[380:395, 5:20] = (20, 20, 20)  # a dark speck in a corner, far from the shirt
    rgb[360:400, 100:300] = (120, 120, 120)  # a shadow under the shirt, larger than max_part of it
    out = cutout.refine(m, rgb, max_part=0.05)
    assert not out[388, 12] and not out[380, 200]


def test_refine_fills_holes():
    m = tshape()
    rgb = paint(m)
    holed = m.copy()
    holed[200:240, 180:220] = False  # a logo the model took for background
    assert cutout.refine(holed, rgb)[220, 200]


def test_refine_of_an_empty_mask():
    m = np.zeros((40, 40), bool)
    assert not cutout.refine(m, paint(m)).any()


def test_quality_of_a_symmetric_shirt():
    assert cutout.mask_quality(tshape()) == []


def test_quality_flags():
    m = tshape()
    m[60:140, 270:340] = False  # one sleeve missing
    assert "asymmetric" in cutout.mask_quality(m)
    assert cutout.mask_quality(np.zeros((50, 50), bool)) == ["empty"]
    box = np.zeros((100, 100), bool)
    box[10:90, 10:90] = True
    assert cutout.mask_quality(box) == ["blocky"]
    ring = np.zeros((100, 100), bool)
    ring[10:90, 10:14] = ring[10:90, 86:90] = ring[10:14, 10:90] = ring[86:90, 10:90] = True
    assert cutout.mask_quality(ring) == ["sparse"]


def test_white_balance_on_a_neutral_backdrop():
    m = tshape()
    cast = np.array([0.95, 0.97, 1.06])  # a bluish cast on a grey backdrop and a white shirt
    rgb = paint(m, fg=tuple((235 * cast).astype(int)), bg=tuple((215 * cast).astype(int)))
    out, info = cutout.white_balance(rgb, m)
    bg = out[5, 5].astype(int)
    assert info["applied"] and max(bg) - min(bg) <= 3
    shirt = out[200, 200].astype(int)
    assert max(shirt) - min(shirt) <= 6  # the white shirt becomes neutral too


@pytest.mark.parametrize(
    "bg",
    [
        (70, 110, 75),  # a green studio backdrop
        (150, 180, 230),  # strongly blue: not a neutral backdrop
        (40, 40, 40),  # too dark
        (200, 214, 222),  # grey enough, but a gain beyond the limit
    ],
)
def test_white_balance_leaves_other_backdrops_alone(bg):
    m = tshape()
    rgb = paint(m, bg=bg)
    out, info = cutout.white_balance(rgb, m, max_gain=0.05 if bg == (200, 214, 222) else 0.15)
    assert not info["applied"] and (out == rgb).all()


def test_backdrop_of_a_photo_filled_by_the_garment():
    m = np.ones((30, 30), bool)
    assert np.allclose(cutout.backdrop(paint(m), m), (200, 30, 30))


def test_grabcut_finds_the_shirt():
    m = tshape()
    mask = cutout.grabcut_mask(paint(m))
    assert mask[200, 200] and mask[100, 80] and not mask[5, 5]


def test_grabcut_of_a_plain_photo():
    """nothing but backdrop: no garment, GrabCut is not run"""
    assert not cutout.grabcut_mask(np.full((60, 60, 3), 230, np.uint8)).any()


def test_prepare_with_the_model():
    m = tshape()
    img = Image.fromarray(paint(m))
    small = np.array(Image.fromarray(m).resize((320, 320), Image.NEAREST))
    out, mask, info = cutout.prepare(img, FakeSession(small))
    assert info["mask"] == "u2net" and info["flags"] == [] and mask[200, 200] and not mask[5, 5]
    assert info["wb"]["applied"] and out.tobytes() == img.tobytes()  # a grey backdrop without a cast: unchanged


def test_prepare_without_the_model_uses_grabcut():
    m = tshape()
    img = Image.fromarray(paint(m)).convert("RGBA")
    out, mask, info = cutout.prepare(img, None)
    assert info["mask"] == "grabcut" and mask[200, 200] and not mask[5, 5]
    assert out.mode == "RGB" and out.size == img.size


def cut_out_picture(shadow=True):
    """a shirt already cut out: transparent around it, with a soft shadow"""
    m = tshape()
    a = np.zeros(m.shape + (4,), np.uint8)
    a[m] = (200, 30, 30, 255)
    if shadow:
        a[360:368, 130:270] = (0, 0, 0, 120)
    return m, Image.fromarray(a)


def test_a_transparent_background_is_the_cut_out():
    m, img = cut_out_picture()
    assert (cutout.alpha_mask(img) == m).all()  # the shadow is not the shirt
    assert cutout.alpha_mask(img.convert("RGB")) is None
    assert cutout.alpha_mask(Image.new("RGBA", (40, 40), (9, 9, 9, 255))) is None  # an alpha channel not used
    assert cutout.alpha_mask(Image.new("RGBA", (40, 40), (9, 9, 9, 0))) is None  # nothing on it


def test_prepare_of_a_small_cut_out_picture():
    """made larger, no model asked, and the shirt's colour around it (no backdrop that could bleed into its sides)"""
    m, img = cut_out_picture()
    out, mask, info = cutout.prepare(img, None)
    assert info == {"mask": "alpha", "flags": [], "wb": {"applied": False}}
    assert out.size == (cutout.SMALL, cutout.SMALL) and mask.shape == out.size
    assert abs(mask.mean() - m.mean()) < 0.01
    assert np.abs(np.asarray(out).astype(int) - (200, 30, 30)).max() <= 12


def test_prepare_of_a_large_cut_out_picture(monkeypatch):
    monkeypatch.setattr(cutout, "SMALL", 400)
    m, img = cut_out_picture()
    out, mask, _ = cutout.prepare(img, None)
    assert out.size == img.size and (mask == m).all()


def test_model_path(monkeypatch, tmp_path):
    monkeypatch.delenv("FLKM_U2NET", raising=False)
    monkeypatch.setattr(cutout, "MODEL_FILE", tmp_path / "models" / "u2net.onnx")
    assert cutout.model_path() is None
    (tmp_path / "models").mkdir()
    (tmp_path / "models" / "u2net.onnx").write_bytes(b"model")
    assert cutout.model_path() == tmp_path / "models" / "u2net.onnx"  # in the app's folder (the exe has it)
    other = tmp_path / "other.onnx"
    monkeypatch.setenv("FLKM_U2NET", str(other))
    assert cutout.model_path() == tmp_path / "models" / "u2net.onnx"  # FLKM_U2NET names no file: not used
    other.write_bytes(b"model")
    assert cutout.model_path() == other


def test_session_is_opened_once_on_the_cpu(monkeypatch, tmp_path):
    opened = []
    model = tmp_path / "u2net.onnx"
    model.write_bytes(b"model")
    monkeypatch.setattr(cutout, "model_path", lambda: model)
    monkeypatch.setattr(cutout, "_session", None)
    monkeypatch.setattr(cutout.ort, "InferenceSession", lambda path, providers: opened.append((path, providers)) or 7)
    assert cutout.session() == 7 and cutout.session() == 7
    assert opened == [(str(model), ["CPUExecutionProvider"])]


def test_no_session_without_the_model(monkeypatch):
    monkeypatch.setattr(cutout, "model_path", lambda: None)
    monkeypatch.setattr(cutout, "_session", None)
    assert cutout.session() is None
