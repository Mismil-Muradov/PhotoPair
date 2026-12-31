# PhotoPair Archive 0.3 • Фотоархив

## Быстрый запуск на Windows

Распакуйте архив полностью. Откройте PhotoPairArchive.exe рядом с папкой _internal. Сборка без цифровой подписи. Не отключайте средства защиты. Для первой проверки выберите папку Examples из комплекта. Для рабочего архива сначала сделайте независимую резервную копию.

1. Нажмите «Выбрать папку». Вложенные папки входят в поиск. Сканирование не изменяет снимки. Форматы JPEG, PNG, BMP, TIFF и WebP до 50 Мп. Для многостраничных файлов сравнение картинок использует первый кадр. Расширения HEIC, RAW и видео пропускаются. Для ошибок чтения есть «Пропущено».
2. Выберите режим над таблицей. «Точные копии» показывает лишние экземпляры слева и сохраняемый файл справа. «Похожие кадры» предназначены только для просмотра. При совпадении имени и размера у разных файлов есть специальный четвёртый фильтр. В папке Examples ожидаются одна точная копия и два разных файла same.bmp одинакового размера. Рисунки синтетические.
3. Для переноса одной точной копии выберите её в режиме «Точные копии» и нажмите «В карантин». Убедитесь, что файл действительно лишний именно в этой папке. Сравнение повторяется перед переносом. Во время работы не изменяйте файлы другими программами. Восстановление через «Карантин» при том же корне архива. Выберите перемещённый файл внутри .PhotoPair-quarantine. Исходная структура подпапок сохранена. Перезапись запрещена. Карантин занимает место на диске, безвозвратного удаления нет.
4. Укажите категорию, условный код без ФИО и этап. Нажмите «Сохранить метки». Для нескольких строк используйте Ctrl или Shift. При групповой разметке все три поля заменяются. Метки образуют виртуальные папки, оригиналы остаются на своих местах. Поиск учитывает путь, код, этап и дату. Звёздочка у даты означает время изменения файла. Страницы содержат до 500 строк.
5. После разметки нажмите «Обновить». Знак ? означает непроверенную подсказку по названию или общей композиции кадра. Для подсказки по примерам нужны хотя бы два разных размеченных изображения одной категории. При сомнениях оставляйте «Без категории». Метки по виду операции не являются медицинскими заключениями. Показатель контраста границ зависит от фона и деталей, не выбирайте по нему оригинал автоматически.
6. Для коллажа выберите два снимка с Ctrl, нажмите «Открыть пару» и проверьте код, личность и порядок. Редактор принимает JPEG, PNG и WebP. Не полагайтесь на автомаски без визуальной проверки.

## Конфиденциальность

Метки, путь и контрольная сумма размеченных снимков сохраняются в %LOCALAPPDATA%/PhotoPair/catalog.sqlite без дополнительного шифрования. Метки привязаны к пути и содержимому файла. Смена пути или правка снимка потребует повторной разметки. Очистка базы удалит метки. Используйте защищённый компьютер и локальные папки с ограниченным доступом. Облачная синхронизация папок может передавать данные независимо от приложения. Не отправляйте реальные кадры, базу или скриншоты архива в GitHub. Программа не определяет личность пациента.

## English • Installation and design

With Python 3.12 and Tk installed, run these commands in the repository root.

```
python -m pip install -r requirements.txt
python -m unittest -v
python archive.py
```

The Russian-language archive opens the paired editor for two selected images. Scan a local folder, review the results and assign procedure, pseudonymous case code and stage. The local SQLite catalog is unencrypted. Use approved protected storage and independent backups. Never submit patient records to the issue tracker.

Exact matching groups by size and SHA-256, then compares the actual byte streams. The review action verifies both files again and rejects hard links. Only one confirmed extra copy at a time may move to a reversible quarantine under the scan root. Nothing is permanently deleted. Identical bytes do not prove that a file is redundant in its original context.

Near-match suggestions use a 63-bit DCT fingerprint, bounded candidate buckets and a Hamming distance of at most five. Results are approximate, not exhaustive. Similarity cannot identify people. Nonidentical files with matching names and sizes have a separate comparison view. Category hints use path keywords or normalized luminance patterns from up to 60 manually labeled examples per class. Suggestions can be wrong, especially when backgrounds match. They never authorize file moves. No clinical validation is claimed.
