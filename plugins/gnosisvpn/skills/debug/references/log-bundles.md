# Log bundles

A user's exported bundle (`.log.zst`, often ~300 MB) is one file: system
info, app logs, daemon (root) logs and worker logs per day, each part opened
by a `===== … =====` header. List the headers with `zstd -dc <bundle> | grep
-n '^====='`, then slice by line range before grepping: the same log line
can appear in the app and the worker part.

- App `status:` / `frontend:` lines give the connect phases as the UI saw
  them: securing → paying_requested → paying_sent → Connected.
- Worker parts: filter as in [client](client.md#logs-config-data).
- Bundles linked from a Google Drive folder can be fetched with a gcloud
  token (`gcloud auth print-access-token`, Drive v3 `files?q='<folder>' in
  parents`, then `files/<id>?alt=media`). The login needs
  `gcloud auth login --enable-gdrive-access` once; without it Drive answers
  403 `ACCESS_TOKEN_SCOPE_INSUFFICIENT`.
