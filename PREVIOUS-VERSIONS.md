# MasterCut source archive

The root contains the standalone desktop recorder as supplied in MasterCut-desktop.zip.
Its 118 original project files were recorded in commit `4fbeb0e`. The earlier
source packages below each occupy their own directory so their entry points,
tests and relative imports retain their original layout.

| Location | Supplied source package | Files in original package |
| --- | --- | ---: |
| Project root | `MasterCut-desktop.zip` | 118 |
| [milestones/backend-v0.1](milestones/backend-v0.1/) | `MasterCut_Backend_v0.1.zip` | 14 |
| [milestones/windows-setup-v0.2](milestones/windows-setup-v0.2/) | `MasterCut_Windows_Setup_v0.2.zip` | 20 |
| [milestones/libobs-v0.3.1](milestones/libobs-v0.3.1/) | `MasterCut_Libobs_v0.3.1_Experimental.zip` | 22 |
| [milestones/original-main](milestones/original-main/) | `MasterCut-main.zip` | 19 |
| [milestones/windows-detection](milestones/windows-detection/) | `MasterCut-windows-detection.zip` | 24 |
| [milestones/window-recorder](milestones/window-recorder/) | `MasterCut-window-recorder.zip` | 27 |
| [milestones/recorder-step1](milestones/recorder-step1/) | `MasterCut-recorder-step1.zip` | 27 |
| [milestones/recorder-step2](milestones/recorder-step2/) | `MasterCut-recorder-step2 (1).zip` | 35 |
| [milestones/game-capture](milestones/game-capture/) | `MasterCut-gamecapture (1).zip` | 35 |
| [milestones/game-audio](milestones/game-audio/) | `MasterCut-game-audio (1).zip` | 39 |
| [milestones/audio-pipe-fix](milestones/audio-pipe-fix/) | `MasterCut-audio-pipe-fix (1).zip` | 42 |

The two original-main downloads had identical bytes. Their source appears once.
The three Kate editor swap files in the older packages were omitted. Historical
setup instructions and test reports describe their respective snapshots.

The integrated application is on `integration/windows-capture-pyav`. Open a pull
request from that branch for the Windows implementation.

The archive now omits the personal game launchers and uses generic executable names in their documentation.
