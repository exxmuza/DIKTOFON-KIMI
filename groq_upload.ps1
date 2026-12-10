param(
    [Parameter(Mandatory=$true)][string]$Key,
    [Parameter(Mandatory=$true)][string]$WavPath,
    [string]$Model = "whisper-large-v3-turbo",
    [string]$Lang = "ru"
)
[Console]::OutputEncoding = [Text.Encoding]::UTF8
Add-Type -AssemblyName System.Net.Http
$client = New-Object System.Net.Http.HttpClient
$client.DefaultRequestHeaders.Authorization = New-Object System.Net.Http.Headers.AuthenticationHeaderValue("Bearer", $Key)
$content = New-Object System.Net.Http.MultipartFormDataContent
$content.Add((New-Object System.Net.Http.StringContent($Model)), "model")
$content.Add((New-Object System.Net.Http.StringContent($Lang)), "language")
$content.Add((New-Object System.Net.Http.StringContent("json")), "response_format")
$bytes = [IO.File]::ReadAllBytes($WavPath)
$fileContent = [System.Net.Http.ByteArrayContent]::new($bytes)
$fileContent.Headers.ContentType = [System.Net.Http.Headers.MediaTypeHeaderValue]::Parse("audio/wav")
$content.Add($fileContent, "file", "voice.wav")
try {
    $resp = $client.PostAsync("https://api.groq.com/openai/v1/audio/transcriptions", $content).Result
    $body = $resp.Content.ReadAsStringAsync().Result
    if (-not $resp.IsSuccessStatusCode) {
        Write-Host ("HTTP " + [int]$resp.StatusCode + " ERROR: " + $body)
        exit 1
    }
    $json = $body | ConvertFrom-Json
    Write-Host $json.text
} finally {
    $client.Dispose()
}
