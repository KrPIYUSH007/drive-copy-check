// Paste the Google Drive folder ID between the quotes, then run exportDriveMetadata.
const ROOT_ID = "PASTE_FOLDER_ID_HERE";

function exportDriveMetadata() {
  if (!/^[A-Za-z0-9_-]+$/.test(ROOT_ID) || ROOT_ID === "PASTE_FOLDER_ID_HERE") {
    throw new Error("Set ROOT_ID to the Google Drive folder ID.");
  }
  const folders = [{ id: ROOT_ID, path: "" }];
  let count = 0;
  while (folders.length) {
    const folder = folders.pop();
    let pageToken;
    do {
      const page = Drive.Files.list({
        q: `'${folder.id}' in parents and trashed = false`,
        fields: "nextPageToken,files(id,name,mimeType,size,md5Checksum)",
        pageSize: 1000,
        pageToken
      });
      for (const file of page.files || []) {
        const path = folder.path + file.name;
        if (file.mimeType === "application/vnd.google-apps.folder") {
          folders.push({ id: file.id, path: path + "/" });
        } else {
          console.log(JSON.stringify({
            path,
            bytes: file.size ?? null,
            md5: file.md5Checksum ?? null
          }));
          count++;
        }
      }
      pageToken = page.nextPageToken;
    } while (pageToken);
  }
  console.log(`Total files: ${count}`);
}
