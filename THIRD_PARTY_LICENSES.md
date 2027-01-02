# Third-party licenses

FL Kits Manager is licensed under the PolyForm Noncommercial License 1.0.0 (see `LICENSE.md`). The exe also holds the
software and the model below, each under its own license. The exe's `licenses` folder has the full texts: the
license files each package ships (one folder per package) and, in `licenses\common`, the GPL-3.0, LGPL-3.0 and
Apache-2.0 texts.

| Component | What it does in the app | License | Source |
|---|---|---|---|
| U2-Net model (`u2net.onnx`, the copy published by rembg) | Cuts the garment out of a photo (kits from photos) | Apache-2.0, Copyright (c) Xuebin Qin | https://github.com/xuebinqin/U-2-Net, https://github.com/danielgatis/rembg |
| Python | Runs the app | PSF License | https://www.python.org |
| Qt for Python: PySide6 (PySide6_Essentials, PySide6_Addons), shiboken6, and the Qt libraries they hold | The windows | LGPL-3.0 (also GPL-2.0 / GPL-3.0) | https://www.qt.io/qt-for-python |
| Pillow | Images | MIT-CMU (HPND) | https://python-pillow.github.io |
| NumPy | Arrays | BSD-3-Clause (with parts under 0BSD, MIT, Zlib, CC0-1.0) | https://numpy.org |
| ONNX Runtime (onnxruntime) | Runs the U2-Net model | MIT | https://onnxruntime.ai |
| FlatBuffers (flatbuffers) | Used by ONNX Runtime | Apache-2.0 | https://github.com/google/flatbuffers |
| Protocol Buffers (protobuf) | Used by ONNX Runtime | BSD-3-Clause | https://github.com/protocolbuffers/protobuf |
| packaging | Used by ONNX Runtime | Apache-2.0 or BSD-2-Clause | https://github.com/pypa/packaging |
| OpenCV (opencv-python-headless) | Image processing (cut-out, folds and shadows) | Apache-2.0 (the wheel's packaging: MIT; its third-party parts: see its files) | https://opencv.org |
| SciPy | The smooth map from a photo to the kit model | BSD-3-Clause (with bundled parts under their own licenses) | https://scipy.org |

`flkm/photokit/fm_folds.png` (the folds FM mapping takes away) was computed from the Football Manager kit images of
FM Slovakia (https://fmslovakia.com), with permission; it holds no kit, crest or sponsor.

`flkm/photokit/fm3d_fm27.npz`, `fm3d_fm24.npz` (the pixel maps of `kits --method fm27-3d/fm24-3d`) and
`fm3d_to_fm27.npz` (the one of the export for Football Manager) were measured
from calibration images the app's author made (each pixel encodes its own place) after conversion by the FM Tigrotto
online kit converter (https://fmtigrotto.com/tools/kit-converter-online): they hold only pixel positions, no kit
image.

`flkm/fantasy/data/fabrics` (the grain of the fantasy kits' cloth) are height maps of real fabrics from ambientCG
(https://ambientcg.com) and Poly Haven (https://polyhaven.com), CC0 (public domain); `SOURCES.txt` there names each one.
`flkm/fantasy/data/fonts` (the number and name fonts of the fantasy kits) were cut from kits of the GigaPack 1.0 by
MatoZanato and its contributors and of league packs shared on the FL Mod Studio Discord; `SOURCES.txt` there names the
pack and the authors of each one. They stay under their authors' terms: the license of FL Kits Manager does not cover them.

`flkm/fantasy/data/brands.json` and `answers.zip` hold names and facts from Wikidata (CC0), and the addresses of logos on
Wikimedia's sites. The names of companies in them and in `corrections.json` are trademarks of their owners; no logo is in the app or its source.

The Qt libraries are in the exe's folder as separate files (the exe is built as one folder, not one file): they can be
replaced by other builds of the same Qt version, as the LGPL allows. Their source is at https://download.qt.io.

The app does not use rembg's code: it runs the same steps on the model with ONNX Runtime (rembg: MIT, Copyright (c)
Daniel Gatis).
