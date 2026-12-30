# Libretto
<div align="center">
  <img src="assets/libretto_icon.png" alt="Libretto" width="300">
  <p>
    <a href="https://github.com/Nicolas-Gth/libretto/blob/main/LICENSE"><img src="https://img.shields.io/github/license/Nicolas-Gth/libretto?style=flat&color=blue" alt="License"></a>
    <img src="https://img.shields.io/badge/OS-Windows%20%7C%20macOS%20%7C%20Linux-success?style=flat" alt="Supported OS">
    <img src="https://img.shields.io/badge/Python-3.x-yellow?style=flat&logo=python&logoColor=white" alt="Python">
    <a href="https://github.com/Nicolas-Gth/libretto/stargazers"><img src="https://img.shields.io/github/stars/Nicolas-Gth/libretto?style=flat&color=gold" alt="Stars"></a>
    <a href="https://github.com/Nicolas-Gth/libretto/pulse"><img src="https://img.shields.io/github/commit-activity/m/Nicolas-Gth/libretto?style=flat&color=007ec6" alt="Commits per month"></a>
  </p>
</div>

Libretto is a desktop library manager for your media collection, with a download tab backed by yt-dlp and Soulseek.

## Preview
<p align="center">
  <img alt="library tab" src="https://github.com/user-attachments/assets/da441416-fdfe-43a6-bd94-3f6dc8d79946" width="45%" align="middle"/>

  <img alt="downloader tab" src="https://github.com/user-attachments/assets/6084047d-1291-4777-b9ee-2010c35fb514" width="45%" align="middle"/>
</p>

## Features

### Library
- Browse and manage the audio files in your library folder.
- Edit metadata and do batch identification of missing tags, covers, and lyrics.
- Audio normalization for consistent playback volume.
- Reorganize files with a configurable folder/filename structure.
- Built-in media player.

### Downloads
- Download media in your preferred quality, bitrate, and format (MP4, MP3, Opus, or keep the original FLAC) from YouTube or Soulseek.
- Automatically fetches track info and lyrics.
- Warns you if videos from your playlist are no longer accessible, private or age-restricted so you can search for an alternative or set a cookies file.

## Installation

### Download
<div align="center">
  <a href="https://github.com/Nicolas-Gth/libretto/releases/latest/download/libretto-setup.exe"><img src="https://img.shields.io/github/v/release/Nicolas-Gth/libretto?style=for-the-badge&color=2ea043&labelColor=2ea043&label=%E2%86%93%20Download%20for%20Windows" alt="Download Latest Version for Windows"></a>
  <a href="https://github.com/Nicolas-Gth/libretto/releases/latest/download/libretto.zip"><img src="https://img.shields.io/github/v/release/Nicolas-Gth/libretto?style=for-the-badge&color=2ea043&labelColor=2ea043&label=%E2%86%93%20Download%20for%20MacOS/Linux" alt="Download Latest Version for MacOS/Linux"></a>
</div>
<br>

Alternatively you can clone this repository with `git clone https://github.com/Nicolas-Gth/libretto.git`

Both should be done in the directory where you want the app to be installed (your user folder for example).

### Windows Users
Run `libretto-setup.exe`

### macOS & Linux Users
Depending on your desktop environment, you might be able to double-click `install.sh` or right-click it and select *Run in Terminal* or a similar option.

If that isn't possible, open a terminal and do these commands:
```bash
# Go to the project root directory:
# replace the line after the cd command with the path to where you downloaded the folder
# you can get the path by right clicking on the app folder-> copy folder path
cd /path/to/the/extracted/app/folder

# Run the installer:
./install.sh
```
If you encounter a permission issue, run the following line in the same powershell as mentioned above:
```bash
# Make the script executable
chmod +x install.sh
```

## Troubleshooting
### Windows
- If you encounter a permission issue due to Windows policies, run the following line in a powershell:
```powershell
Set-ExecutionPolicy -ExecutionPolicy Unrestricted -Scope CurrentUser
```
- For antivirus issues, add the project folder to exceptions

### macOS & Linux
- Make sure the script is executable: `chmod +x install.sh`
- For permission issues, the script will prompt for your password when needed
- If the launcher couldn't install the needed packages you might have to install them manually. This process will depend on your OS and you will have to install the following:
  - Python 3, pip, and FFmpeg using your package manager
  - ```pip3 install -r requirements.txt```

## License
This project is licensed under the [GNU GPL v3](LICENSE).

Interface icons are from [Lucide](https://lucide.dev) and licensed under the ISC License (see `assets/ui/LICENSE-lucide.txt`).
