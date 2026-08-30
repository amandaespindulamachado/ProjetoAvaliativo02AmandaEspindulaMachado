param(
    [string]$remoteUrl = "https://github.com/amandaespindulamachado/ProjetoAvaliativo02AmandaEspindulaMachado.git"
)

Write-Host "Starting automated commit script..."

# Ensure git is available
if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-Error "git not found in PATH. Install git and rerun this script."
    exit 1
}

# Initialize repo if needed
$inside = & git rev-parse --is-inside-work-tree 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Repository not initialized. Initializing git repository..."
    git init
    git add -A
    git commit -m "chore: initial commit (automated)"
}

# Create branch
git checkout -b auto/commits

# Create 10 incremental commits
for ($i=1; $i -le 10; $i++) {
    $dir = ".auto_commits"
    if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir | Out-Null }
    $file = "$dir/commit-$i.txt"
    $content = "Auto commit $i of 10`nTimestamp: $(Get-Date -Format o)`n"
    $content | Out-File -FilePath $file -Encoding utf8
    git add $file
    git commit -m "chore: auto commit $i/10 - add $file"
}

# Ensure remote exists
$origin = (& git remote get-url origin 2>$null) -join ""
if (-not $origin) {
    Write-Host "No origin remote found. Adding remote: $remoteUrl"
    git remote add origin $remoteUrl
} else {
    Write-Host "Origin remote is: $origin"
}

# Attempt to push
Write-Host "Attempting to push branch 'auto/commits' to 'origin'..."
& git push -u origin auto/commits
if ($LASTEXITCODE -ne 0) {
    Write-Warning "Push failed (likely due to authentication). Run the script locally or push manually after configuring credentials."
} else {
    Write-Host "Push succeeded. Branch 'auto/commits' pushed to origin."
}
