"""Use Windows OCR on an image and return recognized lines with coordinates."""

import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory

from winrt.runtime import ApartmentType, init_apartment, uninit_apartment
from winrt.windows.globalization import Language
from winrt.windows.graphics.imaging import (
    BitmapAlphaMode, BitmapDecoder, BitmapPixelFormat, BitmapTransform,
    ColorManagementMode, ExifOrientationMode,
)
from winrt.windows.media.ocr import OcrEngine
from winrt.windows.storage import FileAccessMode, StorageFile


async def recognize_file(path, language_tag):
    engine = OcrEngine.try_create_from_language(Language(language_tag))
    if engine is None:
        raise RuntimeError(f"Windows OCR 未安装语言 {language_tag}")
    source = await StorageFile.get_file_from_path_async(str(path))
    stream = await source.open_async(FileAccessMode.READ)
    try:
        decoder = await BitmapDecoder.create_async(stream)
        transform = BitmapTransform()
        scale = min(1, OcrEngine.max_image_dimension / max(decoder.pixel_width, decoder.pixel_height))
        transform.scaled_width = max(1, round(decoder.pixel_width * scale))
        transform.scaled_height = max(1, round(decoder.pixel_height * scale))
        bitmap = await decoder.get_software_bitmap_async(
            BitmapPixelFormat.BGRA8, BitmapAlphaMode.IGNORE, transform,
            ExifOrientationMode.IGNORE_EXIF_ORIENTATION, ColorManagementMode.DO_NOT_COLOR_MANAGE,
        )
        try:
            recognition = await engine.recognize_async(bitmap)
            return [dict(text=line.text, words=[dict(text=word.text,
                         x=round(word.bounding_rect.x / scale), y=round(word.bounding_rect.y / scale))
                         for word in line.words]) for line in recognition.lines]
        finally:
            bitmap.close()
    finally:
        stream.close()


def scan_image(data, language_tag="en-US"):
    with TemporaryDirectory(prefix="classroom-ocr-") as folder:
        image = Path(folder) / "scan"
        image.write_bytes(data)
        init_apartment(ApartmentType.MULTI_THREADED)
        try:
            return asyncio.run(recognize_file(image.resolve(), language_tag))
        finally:
            uninit_apartment()
