param([Parameter(Mandatory = $true)][string]$ImagePath)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Runtime.WindowsRuntime

$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
$null = [Windows.Storage.Streams.IRandomAccessStream, Windows.Storage.Streams, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.SoftwareBitmap, Windows.Graphics.Imaging, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapTransform, Windows.Graphics.Imaging, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapBounds, Windows.Graphics.Imaging, ContentType = WindowsRuntime]
$null = [Windows.Globalization.Language, Windows.Globalization, ContentType = WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Media.Ocr.OcrResult, Windows.Foundation, ContentType = WindowsRuntime]

$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.IsGenericMethodDefinition -and $_.GetParameters().Count -eq 1 -and
        $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
} | Select-Object -First 1

function Wait-OcrOperation($Operation, [type]$ResultType) {
    $task = $asTask.MakeGenericMethod($ResultType).Invoke($null, @($Operation))
    $task.GetAwaiter().GetResult()
}

function Get-OcrWords($Bitmap, $OffsetX, $ScaleX) {
    $recognition = Wait-OcrOperation ($engine.RecognizeAsync($Bitmap)) ([Windows.Media.Ocr.OcrResult])
    foreach ($line in $recognition.Lines) {
        foreach ($word in $line.Words) {
            $position = $word.BoundingRect
            [ordered]@{
                text = $word.Text
                x = ($OffsetX + $position.X + $position.Width / 2) / $ScaleX
            }
        }
    }
}

$language = [Windows.Globalization.Language]::new('en-US')
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($language)
if ($null -eq $engine) { throw 'Windows OCR language en-US is unavailable.' }
$path = (Resolve-Path -LiteralPath $ImagePath).Path
$file = Wait-OcrOperation ([Windows.Storage.StorageFile]::GetFileFromPathAsync($path)) ([Windows.Storage.StorageFile])
$stream = Wait-OcrOperation ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
try {
    $decoder = Wait-OcrOperation ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
    # Reference positions on the 1654 x 2339 classroom form. Scale to the decoded image.
    $scaleX = $decoder.PixelWidth / 1654.0
    $scaleY = $decoder.PixelHeight / 2339.0
    $left = [uint32](136 * $scaleX)
    $rows = @(for ($index = 0; $index -lt 14; $index++) {
        $y = 566 + $index * 82 + 8
        $bounds = [Windows.Graphics.Imaging.BitmapBounds]::new()
        $bounds.X = $left
        $bounds.Y = [uint32]($y * $scaleY)
        $bounds.Width = [uint32](1377 * $scaleX)
        $bounds.Height = [uint32](66 * $scaleY)
        $transform = [Windows.Graphics.Imaging.BitmapTransform]::new()
        $transform.Bounds = $bounds
        $operation = $decoder.GetSoftwareBitmapAsync(
            [Windows.Graphics.Imaging.BitmapPixelFormat]::Bgra8,
            [Windows.Graphics.Imaging.BitmapAlphaMode]::Ignore,
            $transform,
            [Windows.Graphics.Imaging.ExifOrientationMode]::IgnoreExifOrientation,
            [Windows.Graphics.Imaging.ColorManagementMode]::DoNotColorManage
        )
        $bitmap = Wait-OcrOperation $operation ([Windows.Graphics.Imaging.SoftwareBitmap])
        try {
            $words = @(Get-OcrWords $bitmap $left $scaleX)
            [ordered]@{ row = $index + 1; words = $words }
        } finally {
            $bitmap.Dispose()
        }
    })
    [ordered]@{ engine = 'Windows.Media.Ocr'; language = $language.LanguageTag; rows = $rows } | ConvertTo-Json -Depth 5 -Compress
} finally {
    $stream.Dispose()
}
