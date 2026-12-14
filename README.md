# Drive Copy Check

Verify that your Windows files have matching copies in Google Drive before removing the local copies. The app compares relative paths, exact byte sizes and MD5 checksums. It never deletes files or signs in to Google. Only metadata is exported from Drive.

## 1. Get the Windows app

Download `DriveCopyCheck.exe` from the repository’s releases and open it. The app is portable and unsigned. If your organization requires signed software, build or run it from source instead.

## 2. Export the Drive folder’s metadata

1. Open [Google Apps Script](https://script.google.com/home) with an account that can access your Drive folder. Create a project.
2. In **Project Settings**, enable **Show “appsscript.json” manifest file in editor**. In the editor, replace the entire manifest with this repository’s [appsscript.json](appsscript.json). It enables the Drive API v3 advanced service and requests read-only metadata access.
3. Replace the contents of the editor’s `Code.gs` with [Code.gs](Code.gs) from this repository. Replace `PASTE_FOLDER_ID_HERE` with the portion after `/folders/` and before any `?` in the Drive folder URL.
4. Save, select **exportDriveMetadata**, and click **Run**. If Google requests permission, review it and select the account that can read the folder. Wait until the execution log says **Execution completed**.

### Paste the log directly

1. In the **Execution log** panel at the bottom of Apps Script, select the full log from **Execution started** through **Execution completed**, then press **Ctrl+C**. Include the **Total files** line. If you closed the panel, open **Executions** in the sidebar and select the completed run to view its log.
2. In Drive Copy Check, click **Paste log…**, press **Ctrl+V**, then select **Use pasted log** at the bottom of the dialog. You can also press **Ctrl+Enter**. The app validates the log before accepting it.

### Or save the log as a UTF-8 text file

1. Copy the full execution log as described above.
2. Open Windows **Notepad** and press **Ctrl+V**.
3. Press **Ctrl+Shift+S** to open **Save as**. Enter `drive-log.txt` for the filename, choose **UTF-8** in the **Encoding** dropdown, and click **Save**.
4. In Drive Copy Check, click **Browse…** next to **Drive execution log** and select `drive-log.txt`.

Google’s [advanced Drive service documentation](https://developers.google.com/apps-script/advanced/drive) explains the service configuration. If the execution log is truncated, export smaller subfolders individually and compare each against its corresponding local subfolder.

## 3. Compare

In the app, choose the matching local folder, paste or open the execution log, then click **Verify**. For one local file, export its immediate parent folder on Drive and select the file. A **Verified** result requires every selected local file to match. Extra Drive files are allowed. Missing metadata, unreadable files, and links or redirected local paths require review.

If the local folder is managed by a sync client, check its sync behavior before removing local files. Moving an ordinary local folder to the Recycle Bin leaves the cloud copy in place. Disk space is recovered when the items leave the Recycle Bin.

## Run and build from source

Use Windows and Python 3.12 or newer with Tkinter installed.

```powershell
py drive_copy_check.py
py drive_copy_check.py --compare "C:\path\to\photos" "C:\path\to\drive-log.txt"
py -m pip install pyinstaller
py -m PyInstaller --clean --noconfirm --onefile --windowed --name DriveCopyCheck drive_copy_check.py
```

The Windows build appears in `dist\DriveCopyCheck.exe`. The command-line form exits with code 0 when all local files verify and code 1 otherwise.
