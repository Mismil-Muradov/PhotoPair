# PhotoPair

## [PhotoPair Archive 0.3 — Фотоархив](ARCHIVE.md)

Run **python archive.py** after installing the dependencies below. Browse local photos, tag cases, compare similar images and quarantine byte-verified duplicates. [Инструкция на русском и English guide](ARCHIVE.md).

## Paired editor

Offline Windows workstation for comparing a pair of photographs. Built for a plastic surgery photography workflow. Russian interface, English export labels. Version 0.2.0 is a prototype for synthetic or authorized evaluation data.

![Registration of a synthetic test pattern](preview.png)

## Try it

Extract the full Windows package and run PhotoPair.exe beside the _internal folder. No installation or account is needed. The executable is unsigned. Alternatively, run from source with Python 3.12 and Tk on Windows.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m unittest -v
.venv\Scripts\python photopair.py
```

1. Click Демо or load demo-before.png on the left and demo-after.png on the right. The second pattern is rotated eight degrees and reduced to 91 percent.
2. Choose Автовыравнивание (auto-align). Compare several landmarks, including ones away from the center. The demo patterns should coincide.
3. If alignment fails, choose Точки (points). Select two widely spaced stable landmarks on the first image and the same two on the second in the same order. Avoid areas that changed. Reset before trying again.
4. Choose Маска (mask) and drag over any identifying details. Найти и закрыть лица attempts frontal face detection. Убрать маску removes the latest rectangle. Alignment is locked while masks exist.
5. Вертикально stacks the pair. Branding is optional. Просмотр opens the composite. Close the preview, then Сохранить PNG opens a mandatory review of both panels. Confirm permission and check the masks before choosing a new file. The PNG is decoded in memory and checked for pixel equality and empty metadata before writing. Очистить всё clears the pair from the interface.

## Processing and limitations

JPEG, PNG or WebP inputs up to 50 MP are orientation-corrected and fitted to a 900 × 1080 canvas. ORB descriptors, ratio filtering and RANSAC estimate a similarity transform from the second image to the first. There is no local reshaping or beauty filtering. Cropping and resampling may change visible detail. No physical scale is inferred. Background matches, camera angle, lighting, pose and lens differences can mislead even when registration succeeds. Reject unsuitable comparisons. Never use the output for measurements or diagnosis.

Masks are opaque pixels in a flattened new RGB PNG. Original EXIF is not copied. OpenCV Haar detection may miss faces, especially profiles, or cover a relevant feature. Inspect both panels including marks, reflections, labels and surroundings. A masked image may still identify someone. No clinical validation or anonymity guarantee is claimed.

The application has no upload, telemetry, project database or automatic image saving. File locations, system caches, cloud backup and access controls are outside its control. Use a protected local folder. Keep original records separate. Obtain appropriate authorization before sharing. Do not submit patient material in issues.

## Maintenance

Run the tests above before proposing a change. Include synthetic reproduction steps, Windows version, expected behavior and observed behavior. Review exported pixels and metadata for any change to the rendering path. See SECURITY.md. Dependencies retain their own licenses.

Build on Windows with the virtual environment active.

```powershell
python -m pip install pyinstaller
python -m PyInstaller --windowed --onedir --collect-data cv2 --name PhotoPair photopair.py
```


