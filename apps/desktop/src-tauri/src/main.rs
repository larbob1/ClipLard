#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::{io::{Read, Write}, path::PathBuf, process::{Command, Stdio}, thread, time::{Duration, Instant}};

// The launch environment is selected by the local operator, never the WebView.
// Development builds require an explicit existing directory: no default-data fallback.
fn configured_data_dir() -> Result<PathBuf, String> {
    let path = std::env::var_os("CLIPLARD_DESKTOP_DATA_DIR")
        .map(PathBuf::from)
        .ok_or("Configure CLIPLARD_DESKTOP_DATA_DIR with an explicit existing backend data directory.")?;
    if !path.is_absolute() {
        return Err("Backend data directory must be absolute.".into());
    }
    let info = std::fs::symlink_metadata(&path)
        .map_err(|_| "Backend data directory unavailable.")?;
    if !info.is_dir() || info.file_type().is_symlink() {
        return Err("Backend data directory must be an existing directory, not a symbolic link.".into());
    }
    let resolved = path.canonicalize().map_err(|_| "Backend data directory unavailable.")?;
    if resolved.parent().is_none() || !resolved.is_dir() {
        return Err("Invalid backend data directory.".into());
    }
    Ok(resolved)
}

// Private launcher: only the typed command handlers below construct arguments.
// The WebView cannot supply executable paths, generic commands or options.
fn run_backend(args: &[&str]) -> Result<serde_json::Value, String> {
    run_backend_input(args, None)
}

fn write_backend_input(mut sink: impl Write, data: &[u8]) -> std::io::Result<()> {
    sink.write_all(data)?;
    sink.flush()
}

fn run_backend_input(args: &[&str], input: Option<Vec<u8>>) -> Result<serde_json::Value, String> {
    // Defense in depth. Individual routes retain their smaller caps.
    if input.as_ref().is_some_and(|data| data.is_empty() || data.len() > 32768) {
        return Err("Invalid backend input size.".into());
    }
    let python = std::env::var_os("CLIPLARD_PYTHON")
        .map(PathBuf::from)
        .ok_or("Configure CLIPLARD_PYTHON with the absolute path to the installed backend interpreter.")?;
    if !python.is_absolute() || !python.is_file() {
        return Err("Configured backend interpreter is not an absolute file path.".into());
    }
    #[cfg(windows)]
    if !python.extension().and_then(|s| s.to_str()).is_some_and(|s| s.eq_ignore_ascii_case("exe")) {
        return Err("Backend interpreter must be a Windows executable.".into());
    }
    let data_dir = configured_data_dir()?;
    let mut command = Command::new(python);
    command.args(["-I", "-m", "cliplard", "--data-dir"]).arg(data_dir).args(args)
        .stdin(if input.is_some() { Stdio::piped() } else { Stdio::null() }).stdout(Stdio::piped()).stderr(Stdio::null());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(0x08000000);
    }
    let mut child = command.spawn().map_err(|_| "Could not start the backend.")?;
    let deadline = Instant::now() + Duration::from_secs(10);
    let input_result = if let Some(data) = input {
        let Some(stdin) = child.stdin.take() else {
            let _ = child.kill();
            let _ = child.wait();
            return Err("Backend input unavailable.".into());
        };
        let (sender, receiver) = std::sync::mpsc::sync_channel(1);
        thread::spawn(move || {
            // The pipe is closed before reporting success. Never accept a
            // receipt when the request was only partially delivered.
            let result = write_backend_input(stdin, &data);
            let _ = sender.send(result);
        });
        Some(receiver)
    } else { None };
    // Drain stdout while the process runs to avoid a full-pipe deadlock.
    let Some(stdout) = child.stdout.take() else {
        let _ = child.kill();
        let _ = child.wait();
        return Err("Backend output unavailable.".into());
    };
    let (sender, receiver) = std::sync::mpsc::sync_channel(1);
    thread::spawn(move || {
        let mut bytes = Vec::new();
        let result = stdout.take(65537).read_to_end(&mut bytes).map(|_| bytes);
        let _ = sender.send(result);
    });
    loop {
        match child.try_wait() {
            Ok(Some(status)) if status.success() => break,
            Ok(Some(_)) => return Err("Backend status command failed.".into()),
            Ok(None) if Instant::now() < deadline => thread::sleep(Duration::from_millis(25)),
            _ => {
                let _ = child.kill();
                let _ = child.wait();
                return Err("Backend status unavailable or timed out.".into());
            }
        }
    }
    if let Some(input_result) = input_result {
        input_result.recv_timeout(deadline.saturating_duration_since(Instant::now()))
            .map_err(|_| "Backend input delivery unverified; inspect before retrying.")?
            .map_err(|_| "Backend input delivery incomplete; inspect before retrying.")?;
    }
    let bytes = receiver.recv_timeout(deadline.saturating_duration_since(Instant::now()))
        .map_err(|_| "Backend output timed out.")?
        .map_err(|_| "Backend output unreadable.")?;
    if bytes.len() > 65536 {
        return Err("Backend status exceeded expected size.".into());
    }
    decode_backend_response(&bytes)
}

// Called only after serde_json has validated the complete bounded document.
// Walk the original bytes, since Value's map representation has already
// collapsed duplicate keys. Decode each key with the same JSON parser so
// escaped Unicode and literal spellings compare by actual string identity.
fn unique_response_keys(bytes: &[u8]) -> Result<(), String> {
    use std::collections::HashSet;
    let mut scopes: Vec<Option<HashSet<String>>> = Vec::new();
    let mut i = 0;
    while i < bytes.len() {
        match bytes[i] {
            b'{' => { scopes.push(Some(HashSet::new())); i += 1; }
            b'[' => { scopes.push(None); i += 1; }
            b'}' | b']' => {
                scopes.pop().ok_or("Invalid backend response nesting.")?;
                i += 1;
            }
            b'"' => {
                let start = i;
                i += 1;
                let mut closed = false;
                while i < bytes.len() {
                    match bytes[i] {
                        b'\\' => i += 2,
                        b'"' => { i += 1; closed = true; break; }
                        _ => i += 1,
                    }
                }
                if !closed || i > bytes.len() {
                    return Err("Invalid backend response string.".into());
                }
                let mut next = i;
                while bytes.get(next).is_some_and(|b| matches!(*b, b' ' | b'\t' | b'\r' | b'\n')) {
                    next += 1;
                }
                if bytes.get(next) == Some(&b':') {
                    let keys = scopes.last_mut().and_then(Option::as_mut)
                        .ok_or("Invalid backend response key scope.")?;
                    let key: String = serde_json::from_slice(&bytes[start..i])
                        .map_err(|_| "Invalid backend response key.")?;
                    if !keys.insert(key) {
                        return Err("Duplicate backend response field.".into());
                    }
                }
            }
            _ => i += 1,
        }
    }
    if !scopes.is_empty() {
        return Err("Invalid backend response nesting.".into());
    }
    Ok(())
}

fn decode_backend_response(bytes: &[u8]) -> Result<serde_json::Value, String> {
    if bytes.is_empty() || bytes.len() > 65536 {
        return Err("Invalid backend response size.".into());
    }
    let value: serde_json::Value = serde_json::from_slice(bytes)
        .map_err(|_| "Invalid backend status response.")?;
    unique_response_keys(bytes)?;
    // All fixed desktop commands return structured objects. The frontend
    // still checks the individual response shape, scope and receipt.
    if !value.is_object() {
        return Err("Invalid backend response envelope.".into());
    }
    Ok(value)
}

#[cfg(test)]
mod backend_input_tests {
    use super::{write_backend_input, decode_backend_response};
    use std::io::{self, Write};

    struct ShortWriter { written: usize, limit: usize }
    impl Write for ShortWriter {
        fn write(&mut self, data: &[u8]) -> io::Result<usize> {
            if self.written >= self.limit {
                return Err(io::Error::new(io::ErrorKind::BrokenPipe, "fixture pipe closed"));
            }
            let count = data.len().min(2).min(self.limit - self.written);
            self.written += count;
            Ok(count)
        }
        fn flush(&mut self) -> io::Result<()> { Ok(()) }
    }
    #[test]
    fn response_envelope_rejects_nonobjects_and_invalid_json() {
        assert!(decode_backend_response(b"{\"ok\":true}\n").is_ok());
        for invalid in [b"".as_slice(), b"null", b"[]", b"true", b"1", b"\"text\"",
                        b"{} {}", b"{\"x\":NaN}", b"{\"x\":1e400}", b"{\"x\":"] {
            assert!(decode_backend_response(invalid).is_err());
        }
        assert!(decode_backend_response(&vec![b' '; 65537]).is_err());
    }
    #[test]
    fn response_keys_are_unique_in_each_object() {
        for invalid in [
            br#"{"x":1,"x":2}"#.as_slice(),
            br#"{"x":1,"\u0078":2}"#,
            br#"{"a":[{"x":1,"x":1}]}"#,
            br#"{"\ud83d\ude00":1,"\uD83D\uDE00":2}"#,
            br#"{"a":{"x":1},"a":{"y":2}}"#,
            br#"{"x":1, "x"   : 2}"#,
        ] {
            assert!(decode_backend_response(invalid).is_err());
        }
        for valid in [
            br#"{"a":{"x":1},"b":{"x":2}}"#.as_slice(),
            br#"{"a":[{"x":1},{"x":2}]}"#,
            br#"{"x":"{\"x\":1,\"x\":2}","y":"[{}]"}"#,
            br#"{"x":1,"X":2,"\u0079":3}"#,
            br#"{"a":"escaped quote \" and backslash \\","b":null}"#,
        ] {
            assert!(decode_backend_response(valid).is_ok());
        }
    }
    #[test]
    fn input_delivery_checks_short_writes() {
        let mut complete = ShortWriter { written: 0, limit: 6 };
        assert!(write_backend_input(&mut complete, b"abcdef").is_ok());
        assert_eq!(complete.written, 6);
        let mut broken = ShortWriter { written: 0, limit: 3 };
        assert_eq!(write_backend_input(&mut broken, b"abcdef").unwrap_err().kind(), io::ErrorKind::BrokenPipe);
        assert_eq!(broken.written, 3);
    }
}

#[tauri::command]
async fn backend_status(page: u32) -> Result<serde_json::Value, String> {
    if page > 40000 { return Err("Invalid page.".into()); }
    tauri::async_runtime::spawn_blocking(move || {
        let page = page.to_string();
        run_backend(&["desktop-status", "--page", &page])
    }).await.map_err(|_| "Backend status task failed.".to_string())?
}

#[tauri::command]
async fn backend_campaign_state(campaign_id: String, paused: bool, expected_mode: String) -> Result<serde_json::Value, String> {
    if campaign_id.len() != 32 || !campaign_id.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b)) ||
        !matches!(expected_mode.as_str(), "manual" | "semi_automatic" | "autonomous") {
        return Err("Invalid campaign state request.".into());
    }
    tauri::async_runtime::spawn_blocking(move || {
        let state = if paused { "paused" } else { "resumed" };
        run_backend(&["desktop-campaign-state", &campaign_id, state, &expected_mode])
    }).await.map_err(|_| "Campaign state task failed.".to_string())?
}

#[tauri::command]
async fn backend_campaign_detail(campaign_id: String) -> Result<serde_json::Value, String> {
    if campaign_id.len() != 32 || !campaign_id.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b)) {
        return Err("Invalid campaign identifier.".into());
    }
    tauri::async_runtime::spawn_blocking(move || run_backend(&["desktop-campaign-detail", &campaign_id]))
        .await.map_err(|_| "Campaign detail task failed.".to_string())?
}

#[tauri::command]
async fn backend_campaign_save(payload: serde_json::Value) -> Result<serde_json::Value, String> {
    if !payload.is_object() {
        return Err("Invalid campaign request.".into());
    }
    let bytes = serde_json::to_vec(&payload).map_err(|_| "Invalid campaign request.")?;
    if bytes.len() > 8192 {
        return Err("Campaign request too large.".into());
    }
    // Bounded stdin keeps campaign text out of process arguments.
    tauri::async_runtime::spawn_blocking(move || run_backend_input(&["desktop-campaign-save"],Some(bytes)))
        .await.map_err(|_| "Campaign save task failed.".to_string())?
}

#[tauri::command]
async fn backend_tasks(page: u32, kind: String, state: String, search: String) -> Result<serde_json::Value,String> {
    if page > 40000 || !matches!(kind.as_str(),"all"|"transcribe"|"render") ||
        !matches!(state.as_str(),"all"|"queued"|"running"|"completed"|"failed"|"review_required"|"cancelled") ||
        search.chars().count()>100 || search.chars().any(|c| c.is_control()) {
        return Err("Invalid task filters.".into());
    }
    tauri::async_runtime::spawn_blocking(move || {
        let page=page.to_string();
        let search=format!("--search={search}");
        run_backend(&["desktop-tasks","--page",&page,"--kind",&kind,"--state",&state,&search])
    }).await.map_err(|_| "Task listing failed.".to_string())?
}

#[tauri::command]
async fn backend_queue_inspection(campaign_id:String,page:u32,kind:String,device:String)->Result<serde_json::Value,String>{
    if !hex_id(&campaign_id,32)||page>40000||
        !matches!(kind.as_str(),"all"|"transcribe"|"render")||
        !matches!(device.as_str(),"all"|"cpu"|"cuda"){
        return Err("Invalid queue inspection selection.".into());
    }
    tauri::async_runtime::spawn_blocking(move||{
        let page=page.to_string();
        let mut args=vec!["queue-inspection",campaign_id.as_str(),"--page",page.as_str(),"--kind",kind.as_str()];
        if device!="all"{args.extend(["--device",device.as_str()]);}
        run_backend(&args)
    }).await.map_err(|_|"Queue inspection unavailable.".to_string())?
}

#[tauri::command]
async fn backend_long_run_history(campaign_id:String,page:u32)->Result<serde_json::Value,String>{
    if !hex_id(&campaign_id,32)||page>40000{
        return Err("Invalid long transcription history selection.".into());
    }
    tauri::async_runtime::spawn_blocking(move||{
        let page=page.to_string();
        run_backend(&["long-transcription-list",campaign_id.as_str(),"--page",page.as_str()])
    }).await.map_err(|_|"Long transcription history unavailable.".to_string())?
}

#[tauri::command]
async fn backend_attempt_evidence(campaign_id:String,run_id:String,page:u32,expected:Option<String>)->Result<serde_json::Value,String>{
    if !hex_id(&campaign_id,32)||!hex_id(&run_id,32)||page>30||
        expected.as_ref().is_some_and(|d|!hex_id(d,64))||(page>0&&expected.is_none()){
        return Err("Invalid attempt evidence selection.".into());
    }
    tauri::async_runtime::spawn_blocking(move||{
        let page=page.to_string();
        let mut args=vec!["long-transcription-evidence-page",campaign_id.as_str(),run_id.as_str(),"--page",page.as_str()];
        if let Some(ref digest)=expected{args.extend(["--expected-snapshot-sha256",digest.as_str()]);}
        run_backend(&args)
    }).await.map_err(|_|"Attempt evidence unavailable.".to_string())?
}

#[tauri::command]
async fn backend_execution_observations(campaign_id:String,run_id:String,expected:Option<String>)->Result<serde_json::Value,String>{
    if !hex_id(&campaign_id,32)||!hex_id(&run_id,32)||expected.as_ref().is_some_and(|d|!hex_id(d,64)){
        return Err("Invalid execution observation selection.".into());
    }
    tauri::async_runtime::spawn_blocking(move||{
        let mut args=vec!["long-transcription-observations",campaign_id.as_str(),run_id.as_str()];
        if let Some(ref digest)=expected{args.extend(["--expected-inventory-sha256",digest.as_str()]);}
        run_backend(&args)
    }).await.map_err(|_|"Execution observation inventory unavailable.".to_string())?
}

#[tauri::command]
async fn backend_long_highlight_review(campaign_id:String,run_id:String,min_ms:u32,target_ms:u32,max_ms:u32,limit:u32,expected:Option<String>)->Result<serde_json::Value,String>{
    if !hex_id(&campaign_id,32)||!hex_id(&run_id,32)||
        min_ms<1000||min_ms>target_ms||target_ms>max_ms||max_ms>120000||
        !(1..=50).contains(&limit)||expected.as_ref().is_some_and(|d|!hex_id(d,64)){
        return Err("Invalid long highlight selection.".into());
    }
    tauri::async_runtime::spawn_blocking(move||{
        let (min_ms,target_ms,max_ms,limit)=(min_ms.to_string(),target_ms.to_string(),max_ms.to_string(),limit.to_string());
        let mut args=vec!["long-transcription-highlights",campaign_id.as_str(),run_id.as_str(),
            "--min-ms",min_ms.as_str(),"--target-ms",target_ms.as_str(),"--max-ms",max_ms.as_str(),"--limit",limit.as_str()];
        if let Some(ref digest)=expected{args.extend(["--expected-review-sha256",digest.as_str()]);}
        run_backend(&args)
    }).await.map_err(|_|"Long highlight review unavailable.".to_string())?
}

#[tauri::command]
async fn backend_long_proposal_preflight(campaign_id:String,run_id:String,min_ms:u32,target_ms:u32,max_ms:u32,limit:u32,expected:String,proposal_sha256:String)->Result<serde_json::Value,String>{
    if !hex_id(&campaign_id,32)||!hex_id(&run_id,32)||!hex_id(&expected,64)||!hex_id(&proposal_sha256,64)||
        min_ms<1000||min_ms>target_ms||target_ms>max_ms||max_ms>120000||!(1..=50).contains(&limit){
        return Err("Invalid long proposal selection.".into());
    }
    tauri::async_runtime::spawn_blocking(move||{
        let (min_ms,target_ms,max_ms,limit)=(min_ms.to_string(),target_ms.to_string(),max_ms.to_string(),limit.to_string());
        run_backend(&["long-transcription-proposal-preflight",campaign_id.as_str(),run_id.as_str(),
            "--min-ms",min_ms.as_str(),"--target-ms",target_ms.as_str(),"--max-ms",max_ms.as_str(),"--limit",limit.as_str(),
            "--expected-review-sha256",expected.as_str(),"--proposal-sha256",proposal_sha256.as_str()])
    }).await.map_err(|_|"Long proposal preflight unavailable.".to_string())?
}

#[tauri::command]
async fn backend_long_clip_lineage(campaign_id:String,run_id:String,min_ms:u32,target_ms:u32,max_ms:u32,limit:u32,expected:String,proposal_sha256:String,expected_lineage:Option<String>)->Result<serde_json::Value,String>{
    if !hex_id(&campaign_id,32)||!hex_id(&run_id,32)||!hex_id(&expected,64)||!hex_id(&proposal_sha256,64)||
        expected_lineage.as_ref().is_some_and(|d|!hex_id(d,64))||
        min_ms<1000||min_ms>target_ms||target_ms>max_ms||max_ms>120000||!(1..=50).contains(&limit){
        return Err("Invalid clip lineage selection.".into());
    }
    tauri::async_runtime::spawn_blocking(move||{
        let (min_ms,target_ms,max_ms,limit)=(min_ms.to_string(),target_ms.to_string(),max_ms.to_string(),limit.to_string());
        let mut args=vec!["long-transcription-clip-lineage",campaign_id.as_str(),run_id.as_str(),
            "--min-ms",min_ms.as_str(),"--target-ms",target_ms.as_str(),"--max-ms",max_ms.as_str(),"--limit",limit.as_str(),
            "--expected-review-sha256",expected.as_str(),"--proposal-sha256",proposal_sha256.as_str()];
        if let Some(ref digest)=expected_lineage{args.extend(["--expected-lineage-sha256",digest.as_str()]);}
        run_backend(&args)
    }).await.map_err(|_|"Clip lineage unavailable.".to_string())?
}

#[tauri::command]
async fn backend_advisory_lineage_history(campaign_id:String,page:u32)->Result<serde_json::Value,String>{
    if !hex_id(&campaign_id,32)||page>40000{
        return Err("Invalid advisory history selection.".into());
    }
    tauri::async_runtime::spawn_blocking(move||{
        let page=page.to_string();
        run_backend(&["long-transcription-lineage-history",campaign_id.as_str(),"--page",page.as_str()])
    }).await.map_err(|_|"Advisory history unavailable.".to_string())?
}

#[tauri::command]
async fn backend_advisory_lineage_save(campaign_id:String,run_id:String,min_ms:u32,target_ms:u32,max_ms:u32,limit:u32,expected:String,proposal_sha256:String,expected_lineage:String,confirmed:bool)->Result<serde_json::Value,String>{
    if !confirmed||!hex_id(&campaign_id,32)||!hex_id(&run_id,32)||!hex_id(&expected,64)||
        !hex_id(&proposal_sha256,64)||!hex_id(&expected_lineage,64)||
        min_ms<1000||min_ms>target_ms||target_ms>max_ms||max_ms>120000||!(1..=50).contains(&limit){
        return Err("Invalid confirmed advisory save selection.".into());
    }
    tauri::async_runtime::spawn_blocking(move||{
        let (min_ms,target_ms,max_ms,limit)=(min_ms.to_string(),target_ms.to_string(),max_ms.to_string(),limit.to_string());
        run_backend(&["long-transcription-lineage-save",campaign_id.as_str(),run_id.as_str(),
            "--min-ms",min_ms.as_str(),"--target-ms",target_ms.as_str(),"--max-ms",max_ms.as_str(),"--limit",limit.as_str(),
            "--expected-review-sha256",expected.as_str(),"--proposal-sha256",proposal_sha256.as_str(),
            "--expected-lineage-sha256",expected_lineage.as_str(),"--confirm-advisory-save"])
    }).await.map_err(|_|"Advisory save outcome unavailable.".to_string())?
}

#[tauri::command]
async fn backend_advisory_lineage_lookup(campaign_id:String,lineage_sha256:String)->Result<serde_json::Value,String>{
    if !hex_id(&campaign_id,32)||!hex_id(&lineage_sha256,64){
        return Err("Invalid advisory lineage lookup.".into());
    }
    tauri::async_runtime::spawn_blocking(move||{
        run_backend(&["long-transcription-lineage-lookup",campaign_id.as_str(),lineage_sha256.as_str()])
    }).await.map_err(|_|"Advisory lineage lookup unavailable.".to_string())?
}

#[tauri::command]
async fn backend_advisory_caption_compatibility(campaign_id:String,run_id:String,min_ms:u32,target_ms:u32,max_ms:u32,limit:u32,expected:String,proposal_sha256:String,expected_lineage:String,trim_start_ms:u32,trim_end_ms:u32,mode:String,expected_compatibility:Option<String>)->Result<serde_json::Value,String>{
    if !hex_id(&campaign_id,32)||!hex_id(&run_id,32)||!hex_id(&expected,64)||
        !hex_id(&proposal_sha256,64)||!hex_id(&expected_lineage,64)||
        expected_compatibility.as_ref().is_some_and(|d|!hex_id(d,64))||
        min_ms<1000||min_ms>target_ms||target_ms>max_ms||max_ms>120000||!(1..=50).contains(&limit)||
        trim_end_ms>120000||trim_end_ms.checked_sub(trim_start_ms).unwrap_or(0)<1000||
        !matches!(mode.as_str(),"segments"|"words"|"emphasis"){
        return Err("Invalid advisory caption selection.".into());
    }
    tauri::async_runtime::spawn_blocking(move||{
        let (min_ms,target_ms,max_ms,limit)=(min_ms.to_string(),target_ms.to_string(),max_ms.to_string(),limit.to_string());
        let (trim_start_ms,trim_end_ms)=(trim_start_ms.to_string(),trim_end_ms.to_string());
        let mut args=vec!["long-transcription-caption-compatibility",campaign_id.as_str(),run_id.as_str(),
            "--min-ms",min_ms.as_str(),"--target-ms",target_ms.as_str(),"--max-ms",max_ms.as_str(),"--limit",limit.as_str(),
            "--expected-review-sha256",expected.as_str(),"--proposal-sha256",proposal_sha256.as_str(),
            "--expected-lineage-sha256",expected_lineage.as_str(),"--trim-start-ms",trim_start_ms.as_str(),
            "--trim-end-ms",trim_end_ms.as_str(),"--mode",mode.as_str()];
        if let Some(ref digest)=expected_compatibility{args.extend(["--expected-compatibility-sha256",digest.as_str()]);}
        run_backend(&args)
    }).await.map_err(|_|"Advisory caption compatibility unavailable.".to_string())?
}

#[tauri::command]
async fn backend_advisory_draft_prepare(campaign_id:String,run_id:String,min_ms:u32,target_ms:u32,max_ms:u32,limit:u32,expected:String,proposal_sha256:String,expected_lineage:String,expected_compatibility:String,trim_start_ms:u32,trim_end_ms:u32,mode:String)->Result<serde_json::Value,String>{
    if !hex_id(&campaign_id,32)||!hex_id(&run_id,32)||!hex_id(&expected,64)||
        !hex_id(&proposal_sha256,64)||!hex_id(&expected_lineage,64)||!hex_id(&expected_compatibility,64)||
        min_ms<1000||min_ms>target_ms||target_ms>max_ms||max_ms>120000||!(1..=50).contains(&limit)||
        trim_end_ms>120000||trim_end_ms.checked_sub(trim_start_ms).unwrap_or(0)<1000||
        !matches!(mode.as_str(),"segments"|"words"|"emphasis"){
        return Err("Invalid advisory draft preparation.".into());
    }
    tauri::async_runtime::spawn_blocking(move||{
        let (min_ms,target_ms,max_ms,limit)=(min_ms.to_string(),target_ms.to_string(),max_ms.to_string(),limit.to_string());
        let (trim_start_ms,trim_end_ms)=(trim_start_ms.to_string(),trim_end_ms.to_string());
        run_backend(&["long-transcription-draft-prepare",campaign_id.as_str(),run_id.as_str(),
            "--min-ms",min_ms.as_str(),"--target-ms",target_ms.as_str(),"--max-ms",max_ms.as_str(),"--limit",limit.as_str(),
            "--expected-review-sha256",expected.as_str(),"--proposal-sha256",proposal_sha256.as_str(),
            "--expected-lineage-sha256",expected_lineage.as_str(),"--expected-compatibility-sha256",expected_compatibility.as_str(),
            "--trim-start-ms",trim_start_ms.as_str(),"--trim-end-ms",trim_end_ms.as_str(),"--mode",mode.as_str()])
    }).await.map_err(|_|"Advisory draft preparation unavailable.".to_string())?
}

#[tauri::command]
async fn backend_advisory_draft_save(campaign_id:String,recipe_json:String,expected_draft:String,confirmed:bool)->Result<serde_json::Value,String>{
    let bytes=recipe_json.as_bytes();
    if !confirmed||!hex_id(&campaign_id,32)||!hex_id(&expected_draft,64)||bytes.is_empty()||bytes.len()>4096||
        !recipe_json.is_ascii()||bytes.contains(&0)||!recipe_json.starts_with('{')||!recipe_json.ends_with('}'){
        return Err("Invalid confirmed advisory draft save.".into());
    }
    tauri::async_runtime::spawn_blocking(move||{
        run_backend(&["long-transcription-draft-save",campaign_id.as_str(),"--recipe-json",recipe_json.as_str(),
            "--expected-draft-sha256",expected_draft.as_str(),"--confirm-advisory-draft-save"])
    }).await.map_err(|_|"Advisory draft save unavailable.".to_string())?
}

#[tauri::command]
async fn backend_advisory_draft_history(campaign_id:String,lineage_sha256:String,page:u32)->Result<serde_json::Value,String>{
    if !hex_id(&campaign_id,32)||!hex_id(&lineage_sha256,64)||page>3{
        return Err("Invalid advisory draft history selection.".into());
    }
    tauri::async_runtime::spawn_blocking(move||{
        let page=page.to_string();
        run_backend(&["long-transcription-draft-history",campaign_id.as_str(),lineage_sha256.as_str(),"--page",page.as_str()])
    }).await.map_err(|_|"Advisory draft history unavailable.".to_string())?
}

#[tauri::command]
async fn backend_advisory_draft_lookup(campaign_id:String,lineage_sha256:String,draft_sha256:String)->Result<serde_json::Value,String>{
    if !hex_id(&campaign_id,32)||!hex_id(&lineage_sha256,64)||!hex_id(&draft_sha256,64){
        return Err("Invalid advisory draft lookup selection.".into());
    }
    tauri::async_runtime::spawn_blocking(move||{
        run_backend(&["long-transcription-draft-lookup",campaign_id.as_str(),lineage_sha256.as_str(),draft_sha256.as_str()])
    }).await.map_err(|_|"Advisory draft lookup unavailable.".to_string())?
}

#[tauri::command]
async fn backend_advisory_draft_replay(campaign_id:String,lineage_sha256:String,draft_sha256:String)->Result<serde_json::Value,String>{
    if !hex_id(&campaign_id,32)||!hex_id(&lineage_sha256,64)||!hex_id(&draft_sha256,64){
        return Err("Invalid advisory draft replay selection.".into());
    }
    tauri::async_runtime::spawn_blocking(move||{
        run_backend(&["long-transcription-draft-replay",campaign_id.as_str(),lineage_sha256.as_str(),draft_sha256.as_str()])
    }).await.map_err(|_|"Advisory draft replay unavailable.".to_string())?
}

#[tauri::command]
async fn backend_advisory_caption_page(campaign_id:String,lineage_sha256:String,draft_sha256:String,page:u32,expected_base:Option<String>)->Result<serde_json::Value,String>{
    if !hex_id(&campaign_id,32)||!hex_id(&lineage_sha256,64)||!hex_id(&draft_sha256,64)||page>249||
        (page!=0&&expected_base.is_none())||expected_base.as_ref().is_some_and(|v|!hex_id(v,64)){
        return Err("Invalid advisory caption page selection.".into());
    }
    tauri::async_runtime::spawn_blocking(move||{
        let page=page.to_string();
        let mut args=vec!["long-transcription-caption-page",campaign_id.as_str(),lineage_sha256.as_str(),draft_sha256.as_str(),"--page",page.as_str()];
        if let Some(ref digest)=expected_base{args.extend(["--expected-base-sha256",digest.as_str()]);}
        run_backend(&args)
    }).await.map_err(|_|"Advisory caption page unavailable.".to_string())?
}

#[tauri::command]
async fn backend_advisory_caption_correction_preview(campaign_id:String,lineage_sha256:String,draft_sha256:String,correction_json:String)->Result<serde_json::Value,String>{
    let bytes=correction_json.into_bytes();
    if !hex_id(&campaign_id,32)||!hex_id(&lineage_sha256,64)||!hex_id(&draft_sha256,64)||
        bytes.is_empty()||bytes.len()>16384||bytes.first()!=Some(&b'{')||bytes.last()!=Some(&b'}')||bytes.contains(&0){
        return Err("Invalid advisory caption correction request.".into());
    }
    // Private caption text goes to bounded stdin, never process arguments.
    // Preserve original JSON bytes for the backend's strict parsing.
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["long-transcription-caption-correction-preview",
        campaign_id.as_str(),lineage_sha256.as_str(),draft_sha256.as_str()],Some(bytes)))
        .await.map_err(|_|"Advisory caption correction preview unavailable.".to_string())?
}

#[tauri::command]
async fn backend_advisory_caption_revision_prepare(campaign_id:String,lineage_sha256:String,draft_sha256:String,expected_revision:String,correction_json:String)->Result<serde_json::Value,String>{
    let bytes=correction_json.into_bytes();
    if !hex_id(&campaign_id,32)||!hex_id(&lineage_sha256,64)||!hex_id(&draft_sha256,64)||!hex_id(&expected_revision,64)||
        bytes.is_empty()||bytes.len()>16384||bytes.first()!=Some(&b'{')||bytes.last()!=Some(&b'}')||bytes.contains(&0){
        return Err("Invalid caption revision preparation.".into());
    }
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["long-transcription-caption-revision-prepare",
        &campaign_id,&lineage_sha256,&draft_sha256,"--expected-revision-sha256",&expected_revision],Some(bytes)))
        .await.map_err(|_|"Caption revision preparation unavailable.".to_string())?
}

#[tauri::command]
async fn backend_advisory_caption_revision_save(campaign_id:String,lineage_sha256:String,draft_sha256:String,expected_revision:String,expected_record:String,expected_generation:String,correction_json:String,confirmed:bool)->Result<serde_json::Value,String>{
    let bytes=correction_json.into_bytes();
    if !confirmed||!hex_id(&campaign_id,32)||!hex_id(&lineage_sha256,64)||!hex_id(&draft_sha256,64)||
        !hex_id(&expected_revision,64)||!hex_id(&expected_record,64)||!hex_id(&expected_generation,64)||
        bytes.is_empty()||bytes.len()>16384||bytes.first()!=Some(&b'{')||bytes.last()!=Some(&b'}')||bytes.contains(&0){
        return Err("Invalid confirmed caption revision save.".into());
    }
    // Private replacement text is stdin only. Never retry a failed write implicitly.
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["long-transcription-caption-revision-save",
        &campaign_id,&lineage_sha256,&draft_sha256,"--expected-revision-sha256",&expected_revision,
        "--expected-record-sha256",&expected_record,"--expected-generation",&expected_generation,"--confirm-private-caption-storage"],Some(bytes)))
        .await.map_err(|_|"Caption revision save unavailable.".to_string())?
}

#[tauri::command]
async fn backend_advisory_caption_revision_history(campaign_id:String,lineage_sha256:String,draft_sha256:String,page:u32)->Result<serde_json::Value,String>{
    if !hex_id(&campaign_id,32)||!hex_id(&lineage_sha256,64)||!hex_id(&draft_sha256,64)||page>2{
        return Err("Invalid caption revision history selection.".into());
    }
    tauri::async_runtime::spawn_blocking(move||{
        let page=page.to_string();
        run_backend(&["long-transcription-caption-revision-history",&campaign_id,&lineage_sha256,&draft_sha256,"--page",&page])
    }).await.map_err(|_|"Caption revision history unavailable.".to_string())?
}

#[tauri::command]
async fn backend_advisory_caption_revision_lookup(campaign_id:String,lineage_sha256:String,draft_sha256:String,record_sha256:String)->Result<serde_json::Value,String>{
    if !hex_id(&campaign_id,32)||!hex_id(&lineage_sha256,64)||!hex_id(&draft_sha256,64)||!hex_id(&record_sha256,64){
        return Err("Invalid caption revision lookup.".into());
    }
    tauri::async_runtime::spawn_blocking(move||run_backend(&["long-transcription-caption-revision-lookup",
        &campaign_id,&lineage_sha256,&draft_sha256,&record_sha256]))
        .await.map_err(|_|"Caption revision lookup unavailable.".to_string())?
}

#[tauri::command]
async fn backend_advisory_caption_revision_replay(campaign_id:String,lineage_sha256:String,draft_sha256:String,record_sha256:String,expected_base:String,expected_revision:String,page:u32)->Result<serde_json::Value,String>{
    if !hex_id(&campaign_id,32)||!hex_id(&lineage_sha256,64)||!hex_id(&draft_sha256,64)||
        !hex_id(&record_sha256,64)||!hex_id(&expected_base,64)||!hex_id(&expected_revision,64)||page>249{
        return Err("Invalid caption revision recovery selection.".into());
    }
    tauri::async_runtime::spawn_blocking(move||{
        let page=page.to_string();
        run_backend(&["long-transcription-caption-revision-replay",&campaign_id,&lineage_sha256,&draft_sha256,
            &record_sha256,"--expected-base-sha256",&expected_base,"--expected-revision-sha256",&expected_revision,"--page",&page])
    }).await.map_err(|_|"Caption revision recovery unavailable.".to_string())?
}

#[tauri::command]
async fn backend_advisory_caption_removal_preview(campaign_id:String,lineage_sha256:String,draft_sha256:String,record_sha256:String)->Result<serde_json::Value,String>{
    if !hex_id(&campaign_id,32)||!hex_id(&lineage_sha256,64)||!hex_id(&draft_sha256,64)||!hex_id(&record_sha256,64){
        return Err("Invalid caption removal preview selection.".into());
    }
    tauri::async_runtime::spawn_blocking(move||run_backend(&["long-transcription-caption-removal-preview",
        &campaign_id,&lineage_sha256,&draft_sha256,&record_sha256]))
        .await.map_err(|_|"Caption removal preview unavailable.".to_string())?
}

#[tauri::command]
async fn backend_advisory_caption_removal_confirmed(campaign_id:String,lineage_sha256:String,draft_sha256:String,record_sha256:String,expected_generation:String,expected_selection_sha256:String,confirmed:bool)->Result<serde_json::Value,String>{
    if !confirmed||!hex_id(&campaign_id,32)||!hex_id(&lineage_sha256,64)||!hex_id(&draft_sha256,64)||
        !hex_id(&record_sha256,64)||!hex_id(&expected_generation,64)||!hex_id(&expected_selection_sha256,64){
        return Err("Invalid confirmed caption removal.".into());
    }
    // Never refresh an outdated confirmation or retry an ambiguous write.
    tauri::async_runtime::spawn_blocking(move||run_backend(&["long-transcription-caption-removal-confirmed",
        &campaign_id,&lineage_sha256,&draft_sha256,&record_sha256,"--expected-generation",&expected_generation,
        "--expected-selection-sha256",&expected_selection_sha256,"--confirm-logical-removal"]))
        .await.map_err(|_|"Caption removal unavailable.".to_string())?
}

#[tauri::command]
async fn backend_advisory_caption_removal_receipt(expected_generation:String,expected_selection_sha256:String)->Result<serde_json::Value,String>{
    if !hex_id(&expected_generation,64)||!hex_id(&expected_selection_sha256,64){
        return Err("Invalid caption removal receipt selection.".into());
    }
    tauri::async_runtime::spawn_blocking(move||run_backend(&["long-transcription-caption-removal-receipt",
        "--expected-generation",&expected_generation,"--expected-selection-sha256",&expected_selection_sha256]))
        .await.map_err(|_|"Caption removal receipt unavailable.".to_string())?
}

#[tauri::command]
async fn backend_advisory_conversion_review(campaign_id:String,lineage_sha256:String,draft_sha256:String,
    caption_selection:String,record_sha256:Option<String>,expected_base:String,expected_revision:String,
    expected_review:Option<String>)->Result<serde_json::Value,String>{
    if !hex_id(&campaign_id,32)||!hex_id(&lineage_sha256,64)||!hex_id(&draft_sha256,64)||
        !hex_id(&expected_base,64)||!hex_id(&expected_revision,64)||
        expected_review.as_ref().is_some_and(|d|!hex_id(d,64))||
        !match (caption_selection.as_str(),record_sha256.as_ref()){
            ("original",None)=>true,
            ("saved_revision",Some(digest))=>hex_id(digest,64),
            _=>false,
        }{
        return Err("Invalid advisory conversion selection.".into());
    }
    tauri::async_runtime::spawn_blocking(move||{
        let mut args=vec!["long-transcription-conversion-review",campaign_id.as_str(),
            lineage_sha256.as_str(),draft_sha256.as_str(),"--expected-base-sha256",expected_base.as_str(),
            "--expected-revision-sha256",expected_revision.as_str()];
        if let Some(ref digest)=record_sha256{args.extend(["--record-sha256",digest.as_str()]);}
        else{args.push("--original-captions");}
        if let Some(ref digest)=expected_review{args.extend(["--expected-review-sha256",digest.as_str()]);}
        run_backend(&args)
    }).await.map_err(|_|"Advisory conversion review unavailable.".to_string())?
}

#[tauri::command]
async fn backend_task_control(task_id: String, action: String, attempts: u32) -> Result<serde_json::Value,String> {
    if task_id.len()!=32 || !task_id.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b)) ||
        !matches!(action.as_str(),"cancel"|"retry") || attempts>3 {
        return Err("Invalid task action.".into());
    }
    tauri::async_runtime::spawn_blocking(move || {
        let attempts=attempts.to_string();
        run_backend(&["desktop-task-control",&task_id,&action,&attempts])
    }).await.map_err(|_| "Task control failed.".to_string())?
}

fn hex_id(value: &str, length: usize) -> bool {
    value.len()==length && value.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}

#[tauri::command]
async fn backend_library(view:String,page:u32,state:String,search:String)->Result<serde_json::Value,String>{
    if !matches!(view.as_str(),"sources"|"candidates"|"exports") || page>40000 ||
        !matches!(state.as_str(),"all"|"recorded"|"unverified"|"expired"|"revoked"|"pending"|"approved"|"rejected"|"prepared"|"exported"|"failed") ||
        search.chars().count()>100 || search.chars().any(|c|c.is_control()) {
        return Err("Invalid library filters.".into());
    }
    tauri::async_runtime::spawn_blocking(move||{
        let page=page.to_string();
        let search=format!("--search={search}");
        run_backend(&["desktop-library",&view,"--page",&page,"--state",&state,&search])
    }).await.map_err(|_|"Library listing failed.".to_string())?
}

#[tauri::command]
async fn backend_library_preview(campaign_id:String,candidate_id:String)->Result<serde_json::Value,String>{
    if !hex_id(&campaign_id,32)||!hex_id(&candidate_id,32){return Err("Invalid candidate.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend(&["desktop-library-preview",&campaign_id,&candidate_id]))
        .await.map_err(|_|"Candidate preview failed.".to_string())?
}

#[tauri::command]
async fn backend_library_review(campaign_id:String,candidate_id:String,decision:String,revision:String,confirmed:bool)->Result<serde_json::Value,String>{
    if !confirmed || !hex_id(&campaign_id,32)||!hex_id(&candidate_id,32)||!hex_id(&revision,64)||
        !matches!(decision.as_str(),"approved"|"rejected"){return Err("Invalid review request.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend(&["desktop-library-review",&campaign_id,&candidate_id,&decision,&revision,"--confirm-reviewed"]))
        .await.map_err(|_|"Review request failed.".to_string())?
}

#[tauri::command]
async fn backend_library_verify(campaign_id:String,clip_id:String)->Result<serde_json::Value,String>{
    if !hex_id(&campaign_id,32)||!hex_id(&clip_id,32){return Err("Invalid export.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend(&["desktop-library-verify",&campaign_id,&clip_id]))
        .await.map_err(|_|"Export verification failed.".to_string())?
}

#[tauri::command]
async fn backend_permission_detail(campaign_id:String,source_id:String)->Result<serde_json::Value,String>{
    if !hex_id(&campaign_id,32)||!hex_id(&source_id,64){return Err("Invalid source.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend(&["desktop-permission-detail",&campaign_id,&source_id]))
        .await.map_err(|_|"Permission detail failed.".to_string())?
}

#[tauri::command]
async fn backend_permission_check(campaign_id:String,source_id:String)->Result<serde_json::Value,String>{
    if !hex_id(&campaign_id,32)||!hex_id(&source_id,64){return Err("Invalid source.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend(&["desktop-permission-check",&campaign_id,&source_id]))
        .await.map_err(|_|"Permission check failed.".to_string())?
}

#[tauri::command]
async fn backend_permission_change(payload:serde_json::Value)->Result<serde_json::Value,String>{
    if !payload.is_object(){return Err("Invalid permission request.".into());}
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid permission request.")?;
    if bytes.len()>16384{return Err("Permission request too large.".into());}
    // Evidence is private stdin data, not a process command-line argument.
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-permission-change"],Some(bytes)))
        .await.map_err(|_|"Permission change failed.".to_string())?
}

#[tauri::command]
async fn backend_discovery_folders(campaign_id:String,page:u32)->Result<serde_json::Value,String>{
    if !hex_id(&campaign_id,32)||page>40000{return Err("Invalid folder query.".into());}
    tauri::async_runtime::spawn_blocking(move||{
        let page=page.to_string();
        run_backend(&["desktop-discovery-folders",&campaign_id,"--page",&page])
    }).await.map_err(|_|"Folder listing failed.".to_string())?
}

#[tauri::command]
async fn backend_discovery_detail(campaign_id:String,source_id:String)->Result<serde_json::Value,String>{
    if !hex_id(&campaign_id,32)||!hex_id(&source_id,32){return Err("Invalid folder ID.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend(&["desktop-discovery-detail",&campaign_id,&source_id]))
        .await.map_err(|_|"Folder detail failed.".to_string())?
}

#[tauri::command]
async fn backend_discovery_save(payload:serde_json::Value)->Result<serde_json::Value,String>{
    if !payload.is_object(){return Err("Invalid folder request.".into());}
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid folder request.")?;
    if bytes.len()>16384{return Err("Folder request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-discovery-save"],Some(bytes)))
        .await.map_err(|_|"Folder save failed.".to_string())?
}

#[tauri::command]
async fn backend_discovery_history(campaign_id:String,source_id:String)->Result<serde_json::Value,String>{
    if !hex_id(&campaign_id,32)||!hex_id(&source_id,32){return Err("Invalid folder ID.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend(&["desktop-discovery-history",&campaign_id,&source_id]))
        .await.map_err(|_|"Discovery history failed.".to_string())?
}

#[tauri::command]
async fn backend_discovery_scan(campaign_id:String,source_id:String,revision:String,confirmed:bool)->Result<serde_json::Value,String>{
    if !confirmed||!hex_id(&campaign_id,32)||!hex_id(&source_id,32)||!hex_id(&revision,64){return Err("Invalid scan request.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend(&["desktop-discovery-scan",&campaign_id,&source_id,&revision,"--confirm-scan"]))
        .await.map_err(|_|"Discovery scan failed.".to_string())?
}

#[tauri::command]
async fn backend_discovery_jobs(page:u32,state:String,search:String)->Result<serde_json::Value,String>{
    if page>40000||!matches!(state.as_str(),"all"|"queued"|"running"|"completed"|"failed"|"cancelled")||
        search.chars().count()>100||search.chars().any(|c|c.is_control()){
        return Err("Invalid discovery job filters.".into());
    }
    tauri::async_runtime::spawn_blocking(move||{
        let page=page.to_string();
        let search=format!("--search={search}");
        run_backend(&["desktop-discovery-jobs","--page",&page,"--state",&state,&search])
    }).await.map_err(|_|"Discovery queue unavailable.".to_string())?
}

#[tauri::command]
async fn backend_discovery_cancel(campaign_id:String,job_id:String,revision:String,confirmed:bool)->Result<serde_json::Value,String>{
    if !confirmed||!hex_id(&campaign_id,32)||!hex_id(&job_id,32)||!hex_id(&revision,64){
        return Err("Invalid discovery cancellation.".into());
    }
    tauri::async_runtime::spawn_blocking(move||run_backend(&["desktop-discovery-cancel",&campaign_id,&job_id,&revision,"--confirm-cancel"]))
        .await.map_err(|_|"Discovery cancellation failed.".to_string())?
}

#[tauri::command]
async fn backend_source_audit(campaign_id:String,page:u32,sort:String,search:String)->Result<serde_json::Value,String>{
    if !hex_id(&campaign_id,32)||page>40000||!matches!(sort.as_str(),"path"|"size"|"modified")||
        search.chars().count()>100||search.chars().any(|c|c.is_control()){
        return Err("Invalid source audit.".into());
    }
    tauri::async_runtime::spawn_blocking(move||{
        let page=page.to_string();
        let search=format!("--search={search}");
        run_backend(&["desktop-library-audit",&campaign_id,"--page",&page,"--sort",&sort,&search])
    }).await.map_err(|_|"Source audit failed.".to_string())?
}

// Read-only: the bridge's short deadline is not suitable for actual probing.
#[tauri::command]
async fn backend_inspection_history(campaign_id:String,source_id:String,page:u32)->Result<serde_json::Value,String>{
    if !hex_id(&campaign_id,32)||!hex_id(&source_id,64)||page>40000{
        return Err("Invalid inspection history request.".into());
    }
    tauri::async_runtime::spawn_blocking(move||{
        let page=page.to_string();
        run_backend(&["media-inspection-history",&campaign_id,&source_id,"--page",&page])
    }).await.map_err(|_|"Inspection history unavailable.".to_string())?
}

#[tauri::command]
async fn backend_models_list(page:u32)->Result<serde_json::Value,String>{
    if page>40000{return Err("Invalid model page.".into());}
    tauri::async_runtime::spawn_blocking(move||{
        let page=page.to_string();
        run_backend(&["models-list","--page",&page])
    }).await.map_err(|_|"Model inventory unavailable.".to_string())?
}

#[tauri::command]
async fn backend_resources()->Result<serde_json::Value,String>{
    tauri::async_runtime::spawn_blocking(move||run_backend(&["desktop-resources"]))
        .await.map_err(|_|"Resource status unavailable.".to_string())?
}

#[tauri::command]
async fn backend_resources_save(payload:serde_json::Value)->Result<serde_json::Value,String>{
    if !payload.is_object(){return Err("Invalid resource settings.".into());}
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid resource settings.")?;
    if bytes.len()>4096{return Err("Resource settings too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-resources-save"],Some(bytes)))
        .await.map_err(|_|"Resource settings save failed.".to_string())?
}

#[tauri::command]
async fn backend_workflows(campaign_id:String)->Result<serde_json::Value,String>{
    if !hex_id(&campaign_id,32){return Err("Invalid campaign.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend(&["desktop-workflows",&campaign_id]))
        .await.map_err(|_|"Workflow snapshot unavailable.".to_string())?
}

#[tauri::command]
async fn backend_workflow_save(payload:serde_json::Value)->Result<serde_json::Value,String>{
    if !payload.is_object(){return Err("Invalid workflow request.".into());}
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid workflow request.")?;
    if bytes.len()>8192{return Err("Workflow request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-workflow-save"],Some(bytes)))
        .await.map_err(|_|"Workflow save failed.".to_string())?
}

#[tauri::command]
async fn backend_activity(severity:String,category:String,before:Option<u64>)->Result<serde_json::Value,String>{
    if !["all","info","warning","error"].contains(&severity.as_str())||
       category.len()>32||category.is_empty()||!category.bytes().all(|b|b.is_ascii_lowercase()||b==b'_')||
       before.is_some_and(|v|v==0||v>9007199254740991){
        return Err("Invalid activity filter.".into());
    }
    tauri::async_runtime::spawn_blocking(move||{
        let mut args=vec!["activity-list","--severity",&severity,"--category",&category];
        let number=before.map(|v|v.to_string());
        if let Some(ref n)=number{args.extend(["--before",n.as_str()]);}
        run_backend(&args)
    }).await.map_err(|_|"Activity unavailable.".to_string())?
}

#[tauri::command]
async fn backend_mock_accounts()->Result<serde_json::Value,String>{
    tauri::async_runtime::spawn_blocking(move||run_backend(&["mock-accounts"]))
        .await.map_err(|_|"Mock account inventory unavailable.".to_string())?
}

#[tauri::command]
async fn backend_mock_account_change(payload:serde_json::Value)->Result<serde_json::Value,String>{
    if !payload.is_object(){return Err("Invalid mock account request.".into());}
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid mock account request.")?;
    if bytes.len()>2048{return Err("Mock account request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["mock-account-change"],Some(bytes)))
        .await.map_err(|_|"Mock account change failed.".to_string())?
}

#[tauri::command]
async fn backend_draft_inventory(payload:serde_json::Value)->Result<serde_json::Value,String>{
    let obj=payload.as_object().ok_or("Invalid draft inventory request.")?;
    if obj.len()!=2||!obj.contains_key("campaign_id")||!obj.contains_key("page")||
       !obj["campaign_id"].as_str().is_some_and(|v|hex_id(v,32))||
       !obj["page"].as_u64().is_some_and(|v|v<40){return Err("Invalid draft inventory selection.".into());}
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid draft inventory request.")?;
    if bytes.len()>512{return Err("Draft inventory request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-draft-inventory"],Some(bytes)))
        .await.map_err(|_|"Draft inventory unavailable.".to_string())?
}

#[tauri::command]
async fn backend_draft_review(payload:serde_json::Value)->Result<serde_json::Value,String>{
    let obj=payload.as_object().ok_or("Invalid draft review request.")?;
    if obj.len()!=4||!["mode","campaign_id","draft_id","options"].iter().all(|k|obj.contains_key(*k))||
       !obj["campaign_id"].as_str().is_some_and(|v|hex_id(v,32))||!obj["draft_id"].as_str().is_some_and(|v|hex_id(v,32)){
        return Err("Invalid draft review scope.".into());
    }
    let options=obj["options"].as_object().ok_or("Invalid draft review options.")?;
    match obj["mode"].as_str(){
        Some("references") if options.is_empty()=>{},
        Some("review")=>{
            if options.len()!=6||!["draft_sha256","metadata_revision","metadata_sha256","target_language","translation_revision","translation_sha256"].iter().all(|k|options.contains_key(*k))||
                !options["draft_sha256"].as_str().is_some_and(|v|hex_id(v,64))||
                !options["metadata_sha256"].as_str().is_some_and(|v|hex_id(v,64))||
                !options["metadata_revision"].as_u64().is_some_and(|v|(1..=1000).contains(&v)){
                return Err("Invalid metadata reference.".into());
            }
            if options["target_language"].is_null(){
                if !options["translation_revision"].is_null()||!options["translation_sha256"].is_null(){return Err("Incomplete translation reference.".into());}
            }else if !options["target_language"].as_str().is_some_and(|v|v.len()>=2&&v.len()<=6&&v.is_ascii())||
                !options["translation_revision"].as_u64().is_some_and(|v|(1..=1000).contains(&v))||
                !options["translation_sha256"].as_str().is_some_and(|v|hex_id(v,64)){
                return Err("Invalid translation reference.".into());
            }
        },
        _=>return Err("Invalid draft review mode.".into()),
    }
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid draft review request.")?;
    if bytes.len()>2048{return Err("Draft review request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-draft-review"],Some(bytes)))
        .await.map_err(|_|"Draft review unavailable.".to_string())?
}

#[tauri::command]
async fn backend_export_inventory(payload:serde_json::Value)->Result<serde_json::Value,String>{
    let obj=payload.as_object().ok_or("Invalid export inventory request.")?;
    if obj.len()!=2||!obj.get("campaign_id").and_then(|v|v.as_str()).is_some_and(|v|hex_id(v,32))||
       !obj.get("page").and_then(|v|v.as_u64()).is_some_and(|v|v<400){return Err("Invalid export inventory selection.".into());}
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid export inventory request.")?;
    if bytes.len()>512{return Err("Export inventory request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-export-inventory"],Some(bytes)))
        .await.map_err(|_|"Export inventory unavailable.".to_string())?
}

#[tauri::command]
async fn backend_draft_create(payload:serde_json::Value)->Result<serde_json::Value,String>{
    let obj=payload.as_object().ok_or("Invalid draft creation request.")?;
    let fields=["mode","campaign_id","clip_id","account_id","output_sha256","account_revision","platform","metadata"];
    if !fields.iter().all(|k|obj.contains_key(*k))||
       !["campaign_id","clip_id","account_id"].iter().all(|k|obj[*k].as_str().is_some_and(|v|hex_id(v,32)))||
       !obj["output_sha256"].as_str().is_some_and(|v|hex_id(v,64))||
       !obj["account_revision"].as_u64().is_some_and(|v|(1..=1000000).contains(&v)){return Err("Invalid draft selection.".into());}
    match obj["mode"].as_str(){
        Some("prepare") if obj.len()==8=>{},
        Some("create") if obj.len()==10&&obj.get("confirmed").and_then(|v|v.as_bool())==Some(true)&&
            obj.get("plan_sha256").and_then(|v|v.as_str()).is_some_and(|v|hex_id(v,64))=>{},
        _=>return Err("Explicit exact draft confirmation required.".into()),
    }
    let (title_limit,description_limit)=match obj["platform"].as_str(){
        Some("youtube")=>(100,5000),Some("instagram"|"facebook"|"tiktok")=>(100,2200),Some("snapchat")=>(80,250),
        _=>return Err("Invalid fixture platform.".into()),
    };
    let m=obj["metadata"].as_object().ok_or("Invalid draft metadata.")?;
    if m.len()!=2||!m.get("title").and_then(|v|v.as_str()).is_some_and(|v|!v.trim().is_empty()&&v.chars().count()<=title_limit)||
       !m.get("description").and_then(|v|v.as_str()).is_some_and(|v|v.chars().count()<=description_limit){return Err("Invalid draft metadata.".into());}
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid draft creation request.")?;
    if bytes.len()>16384{return Err("Draft creation request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-draft-create"],Some(bytes)))
        .await.map_err(|_|"Draft creation result unavailable; refresh inventory.".to_string())?
}

#[tauri::command]
async fn backend_slot_reservation(payload:serde_json::Value)->Result<serde_json::Value,String>{
    let obj=payload.as_object().ok_or("Invalid reservation selection.")?;
    let fields=["mode","campaign_id","draft_id","draft_sha256","scheduled_at","timezone","spacing_seconds"];
    if !fields.iter().all(|k|obj.contains_key(*k))||
       !["campaign_id","draft_id"].iter().all(|k|obj[*k].as_str().is_some_and(|v|hex_id(v,32)))||
       !obj["draft_sha256"].as_str().is_some_and(|v|hex_id(v,64))||
       !obj["scheduled_at"].as_u64().is_some_and(|v|v<=4102444800)||
       !obj["spacing_seconds"].as_u64().is_some_and(|v|(60..=86400).contains(&v))||
       !obj["timezone"].as_str().is_some_and(|v|!v.is_empty()&&v.len()<=100&&v.split('/').all(|part|!part.is_empty()&&part.bytes().all(|b|b.is_ascii_alphanumeric()||matches!(b,b'_'|b'+'|b'-')))){
        return Err("Invalid reservation selection.".into());
    }
    match obj["mode"].as_str(){
        Some("prepare") if obj.len()==7=>{},
        Some("reserve") if obj.len()==9&&obj.get("confirmed").and_then(|v|v.as_bool())==Some(true)&&
            obj.get("plan_sha256").and_then(|v|v.as_str()).is_some_and(|v|hex_id(v,64))=>{},
        _=>return Err("Explicit exact reservation confirmation required.".into()),
    }
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid reservation request.")?;
    if bytes.len()>2048{return Err("Reservation request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-slot-reservation"],Some(bytes)))
        .await.map_err(|_|"Reservation result unavailable; inspect calendar.".to_string())?
}

#[tauri::command]
async fn backend_slot_recovery(payload:serde_json::Value)->Result<serde_json::Value,String>{
    let obj=payload.as_object().ok_or("Invalid reservation recovery reference.")?;
    if obj.len()!=9||!["campaign_id","draft_id","account_id"].iter().all(|k|obj.get(*k).and_then(|v|v.as_str()).is_some_and(|v|hex_id(v,32)))||
       !["draft_sha256","export_provenance_sha256"].iter().all(|k|obj.get(*k).and_then(|v|v.as_str()).is_some_and(|v|hex_id(v,64)))||
       !matches!(obj.get("platform").and_then(|v|v.as_str()),Some("youtube"|"instagram"|"facebook"|"tiktok"|"snapchat"))||
       !obj.get("scheduled_at").and_then(|v|v.as_u64()).is_some_and(|v|v<=4102444800)||
       !obj.get("spacing_seconds").and_then(|v|v.as_u64()).is_some_and(|v|(60..=86400).contains(&v))||
       !obj.get("timezone").and_then(|v|v.as_str()).is_some_and(|v|!v.is_empty()&&v.len()<=100&&v.split('/').all(|part|!part.is_empty()&&part.bytes().all(|b|b.is_ascii_alphanumeric()||matches!(b,b'_'|b'+'|b'-')))){
        return Err("Invalid reservation recovery reference.".into());
    }
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid reservation recovery reference.")?;
    if bytes.len()>2048{return Err("Reservation recovery request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-slot-recovery"],Some(bytes)))
        .await.map_err(|_|"Reservation recovery unavailable.".to_string())?
}

#[tauri::command]
async fn backend_attempt_detail(payload:serde_json::Value)->Result<serde_json::Value,String>{
    let obj=payload.as_object().ok_or("Invalid attempt detail reference.")?;
    if obj.len()!=9||!["campaign_id","draft_id","account_id"].iter().all(|k|obj.get(*k).and_then(|v|v.as_str()).is_some_and(|v|hex_id(v,32)))||
       !["draft_sha256","export_provenance_sha256"].iter().all(|k|obj.get(*k).and_then(|v|v.as_str()).is_some_and(|v|hex_id(v,64)))||
       !matches!(obj.get("platform").and_then(|v|v.as_str()),Some("youtube"|"instagram"|"facebook"|"tiktok"|"snapchat"))||
       !obj.get("scheduled_at").and_then(|v|v.as_u64()).is_some_and(|v|v<=4102444800)||
       !obj.get("spacing_seconds").and_then(|v|v.as_u64()).is_some_and(|v|(60..=86400).contains(&v))||
       !obj.get("timezone").and_then(|v|v.as_str()).is_some_and(|v|!v.is_empty()&&v.len()<=100&&v.split('/').all(|part|!part.is_empty()&&part.bytes().all(|b|b.is_ascii_alphanumeric()||matches!(b,b'_'|b'+'|b'-')))){
        return Err("Invalid attempt detail reference.".into());
    }
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid attempt detail reference.")?;
    if bytes.len()>2048{return Err("Attempt detail request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-attempt-detail"],Some(bytes)))
        .await.map_err(|_|"Attempt detail unavailable.".to_string())?
}

#[tauri::command]
async fn backend_journal_recovery(payload:serde_json::Value)->Result<serde_json::Value,String>{
    let obj=payload.as_object().ok_or("Invalid journal recovery request.")?;
    let mode=obj.get("mode").and_then(|v|v.as_str()).ok_or("Invalid journal recovery mode.")?;
    let kind=matches!(obj.get("kind").and_then(|v|v.as_str()),Some("metadata"|"subtitle"|"draft"|"reservation"|"timeline"|"caption"));
    let valid=match mode{
        "inventory"=>obj.len()==1,
        "review"=>obj.len()==2&&kind,
        "acknowledge"=>obj.len()==6&&kind&&
            obj.get("generation").and_then(|v|v.as_str()).is_some_and(|s|hex_id(s,32))&&
            obj.get("review_sha256").and_then(|v|v.as_str()).is_some_and(|s|hex_id(s,64))&&
            obj.get("reviewed_at").and_then(|v|v.as_u64()).is_some_and(|n|n<=4102444800)&&
            obj.get("confirmed").and_then(|v|v.as_bool())==Some(true),
        _=>false,
    };
    if !valid{return Err("Invalid journal recovery request.".into());}
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid journal recovery request.")?;
    if bytes.len()>1024{return Err("Journal recovery request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-journal-recovery"],Some(bytes)))
        .await.map_err(|_|"Journal recovery unavailable.".to_string())?
}

#[tauri::command]
async fn backend_metadata_recovery(payload:serde_json::Value)->Result<serde_json::Value,String>{
    let obj=payload.as_object().ok_or("Invalid metadata recovery reference.")?;
    if obj.len()!=7||!["campaign_id","candidate_id","platform","mode","revision","sha256","base_sha256"].iter().all(|k|obj.contains_key(*k))||
       !["campaign_id","candidate_id"].iter().all(|k|obj[*k].as_str().is_some_and(|s|hex_id(s,32)))||
       !["sha256","base_sha256"].iter().all(|k|obj[*k].as_str().is_some_and(|s|hex_id(s,64)))||
       !matches!(obj["platform"].as_str(),Some("youtube"|"instagram"|"facebook"|"tiktok"|"snapchat"))||
       !matches!(obj["mode"].as_str(),Some("save"|"approve"))||
       !obj["revision"].as_u64().is_some_and(|v|(1..=1000).contains(&v)){
        return Err("Invalid metadata recovery reference.".into());
    }
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid metadata recovery reference.")?;
    if bytes.len()>1024{return Err("Metadata recovery request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-metadata-recovery"],Some(bytes)))
        .await.map_err(|_|"Metadata recovery unavailable.".to_string())?
}

#[tauri::command]
async fn backend_metadata_editor(payload:serde_json::Value)->Result<serde_json::Value,String>{
    let obj=payload.as_object().ok_or("Invalid metadata editor request.")?;
    let mode=obj.get("mode").and_then(|v|v.as_str()).ok_or("Invalid metadata mode.")?;
    let fields=match mode{"open"=>4,"prepare"=>8,"save"=>10,"approve"=>8,"history"=>8,"suggest"=>7,_=>return Err("Invalid metadata mode.".into())};
    if obj.len()!=fields||!["campaign_id","candidate_id"].iter().all(|k|obj.get(*k).and_then(|v|v.as_str()).is_some_and(|v|hex_id(v,32)))||
       !matches!(obj.get("platform").and_then(|v|v.as_str()),Some("youtube"|"instagram"|"facebook"|"tiktok"|"snapchat")){
        return Err("Invalid metadata scope.".into());
    }
    if mode!="open"{
        let revision=obj.get("expected_revision").and_then(|v|v.as_u64()).ok_or("Invalid metadata revision.")?;
        if (if mode=="approve"{revision==0||revision>1000}else if mode=="prepare"||mode=="save"{revision>=1000}else{revision>1000})||
           !obj.get("expected_base_sha256").and_then(|v|v.as_str()).is_some_and(|v|hex_id(v,64))||
           !(if revision==0{obj.get("expected_head_sha256").is_some_and(|v|v.is_null())}
             else{obj.get("expected_head_sha256").and_then(|v|v.as_str()).is_some_and(|v|hex_id(v,64))}){
            return Err("Invalid metadata revision reference.".into());
        }
    }
    if mode=="prepare"||mode=="save"{
        let m=obj.get("metadata").and_then(|v|v.as_object()).ok_or("Invalid metadata fields.")?;
        if m.len()!=3||!["title","description"].iter().all(|k|m.get(*k).and_then(|v|v.as_str()).is_some())||
           !m.get("hashtags").and_then(|v|v.as_array()).is_some_and(|v|v.len()<=10&&v.iter().all(|t|t.as_str().is_some())){
            return Err("Invalid metadata fields.".into());
        }
    }
    if (mode=="save"||mode=="approve")&&obj.get("confirmed").and_then(|v|v.as_bool())!=Some(true){
        return Err("Explicit metadata confirmation required.".into());
    }
    if mode=="save"&&!obj.get("plan_sha256").and_then(|v|v.as_str()).is_some_and(|v|hex_id(v,64)){
        return Err("Invalid metadata plan.".into());
    }
    if mode=="history"&&!obj.get("page").and_then(|v|v.as_u64()).is_some_and(|v|v<200){
        return Err("Invalid metadata history page.".into());
    }
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid metadata editor request.")?;
    if bytes.len()>16384{return Err("Metadata request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-metadata-editor"],Some(bytes)))
        .await.map_err(|_|"Metadata result unavailable; reload before another write.".to_string())?
}

#[tauri::command]
async fn backend_subtitle_recovery(payload:serde_json::Value)->Result<serde_json::Value,String>{
    let reference=payload.as_object().ok_or("Invalid subtitle recovery reference.")?;
    let fields=["selection","plan_sha256","payload_sha256","size_bytes","cue_count","prepared_at"];
    if reference.len()!=fields.len()||!fields.iter().all(|k|reference.contains_key(*k))||
       !["plan_sha256","payload_sha256"].iter().all(|k|reference[*k].as_str().is_some_and(|v|hex_id(v,64)))||
       !reference["size_bytes"].as_u64().is_some_and(|v|(1..=1048576).contains(&v))||
       !reference["cue_count"].as_u64().is_some_and(|v|(1..=2000).contains(&v)){
        return Err("Invalid subtitle recovery reference.".into());
    }
    let obj=reference["selection"].as_object().ok_or("Invalid subtitle recovery selection.")?;
    let selection_fields=["campaign_id","clip_id","target_language","revision","translation_sha256","source_sha256","approved_at","format"];
    if obj.len()!=selection_fields.len()||!selection_fields.iter().all(|k|obj.contains_key(*k))||
       !["campaign_id","clip_id"].iter().all(|k|obj[*k].as_str().is_some_and(|v|hex_id(v,32)))||
       !["translation_sha256","source_sha256"].iter().all(|k|obj[*k].as_str().is_some_and(|v|hex_id(v,64)))||
       !obj["revision"].as_u64().is_some_and(|v|(1..=1000).contains(&v))||
       !obj["approved_at"].as_u64().is_some_and(|v|v<=4102444800&&reference["prepared_at"].as_u64().is_some_and(|p|p>=v&&p<=4102444800))||
       !matches!(obj["format"].as_str(),Some("srt"|"vtt")){
        return Err("Invalid subtitle recovery selection.".into());
    }
    let target=obj["target_language"].as_str().ok_or("Invalid subtitle language.")?;
    let mut parts=target.split('-');
    let primary=parts.next().unwrap_or("");
    if !(2..=3).contains(&primary.len())||!primary.bytes().all(|b|b.is_ascii_lowercase())||
       matches!(target,"und"|"zxx")||parts.next().is_some_and(|p|p.len()!=2||!p.bytes().all(|b|b.is_ascii_uppercase()))||parts.next().is_some(){
        return Err("Invalid subtitle language.".into());
    }
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid subtitle recovery reference.")?;
    if bytes.len()>2048{return Err("Subtitle recovery request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-subtitle-recovery"],Some(bytes)))
        .await.map_err(|_|"Subtitle recovery observation unavailable.".to_string())?
}

#[tauri::command]
async fn backend_subtitle_export(payload:serde_json::Value)->Result<serde_json::Value,String>{
    let obj=payload.as_object().ok_or("Invalid subtitle sidecar selection.")?;
    let fields=["campaign_id","clip_id","target_language","revision","translation_sha256","source_sha256","approved_at","format","confirmed","plan_sha256"];
    if obj.len()!=fields.len()||!fields.iter().all(|k|obj.contains_key(*k))||
       !["campaign_id","clip_id"].iter().all(|k|obj[*k].as_str().is_some_and(|v|hex_id(v,32)))||
       !["translation_sha256","source_sha256"].iter().all(|k|obj[*k].as_str().is_some_and(|v|hex_id(v,64)))||
       !obj["revision"].as_u64().is_some_and(|v|(1..=1000).contains(&v))||
       !obj["approved_at"].as_u64().is_some_and(|v|v<=4102444800)||
       !matches!(obj["format"].as_str(),Some("srt"|"vtt"))||
       obj["confirmed"].as_bool()!=Some(true)||!obj["plan_sha256"].as_str().is_some_and(|v|hex_id(v,64)){
        return Err("Invalid subtitle sidecar reference.".into());
    }
    let target=obj["target_language"].as_str().ok_or("Invalid subtitle language.")?;
    let mut parts=target.split('-');
    let primary=parts.next().unwrap_or("");
    if !(2..=3).contains(&primary.len())||!primary.bytes().all(|b|b.is_ascii_lowercase())||
       matches!(target,"und"|"zxx")||parts.next().is_some_and(|p|p.len()!=2||!p.bytes().all(|b|b.is_ascii_uppercase()))||parts.next().is_some(){
        return Err("Invalid subtitle language.".into());
    }
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid subtitle sidecar selection.")?;
    if bytes.len()>2048{return Err("Subtitle sidecar request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-subtitle-export"],Some(bytes)))
        .await.map_err(|_|"Subtitle export result unavailable; inspect before retrying.".to_string())?
}

#[tauri::command]
async fn backend_subtitle_sidecar(payload:serde_json::Value)->Result<serde_json::Value,String>{
    let obj=payload.as_object().ok_or("Invalid subtitle sidecar selection.")?;
    let fields=["campaign_id","clip_id","target_language","revision","translation_sha256","source_sha256","approved_at","format"];
    if obj.len()!=fields.len()||!fields.iter().all(|k|obj.contains_key(*k))||
       !["campaign_id","clip_id"].iter().all(|k|obj[*k].as_str().is_some_and(|v|hex_id(v,32)))||
       !["translation_sha256","source_sha256"].iter().all(|k|obj[*k].as_str().is_some_and(|v|hex_id(v,64)))||
       !obj["revision"].as_u64().is_some_and(|v|(1..=1000).contains(&v))||
       !obj["approved_at"].as_u64().is_some_and(|v|v<=4102444800)||
       !matches!(obj["format"].as_str(),Some("srt"|"vtt")){
        return Err("Invalid subtitle sidecar reference.".into());
    }
    let target=obj["target_language"].as_str().ok_or("Invalid subtitle language.")?;
    let mut parts=target.split('-');
    let primary=parts.next().unwrap_or("");
    if !(2..=3).contains(&primary.len())||!primary.bytes().all(|b|b.is_ascii_lowercase())||
       matches!(target,"und"|"zxx")||parts.next().is_some_and(|p|p.len()!=2||!p.bytes().all(|b|b.is_ascii_uppercase()))||parts.next().is_some(){
        return Err("Invalid subtitle language.".into());
    }
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid subtitle sidecar selection.")?;
    if bytes.len()>2048{return Err("Subtitle sidecar request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-subtitle-sidecar"],Some(bytes)))
        .await.map_err(|_|"Subtitle sidecar preparation unavailable.".to_string())?
}

#[tauri::command]
async fn backend_translation_recovery(payload:serde_json::Value)->Result<serde_json::Value,String>{
    let obj=payload.as_object().ok_or("Invalid translation recovery reference.")?;
    if obj.len()!=7||!["campaign_id","clip_id","target_language","mode","revision","sha256","base_sha256"].iter().all(|k|obj.contains_key(*k))||
       !["campaign_id","clip_id"].iter().all(|k|obj[*k].as_str().is_some_and(|s|hex_id(s,32)))||
       !["sha256","base_sha256"].iter().all(|k|obj[*k].as_str().is_some_and(|s|hex_id(s,64)))||
       !matches!(obj["mode"].as_str(),Some("save"|"approve"))||
       !obj["revision"].as_u64().is_some_and(|v|(1..=1000).contains(&v)){
        return Err("Invalid translation recovery reference.".into());
    }
    let target=obj["target_language"].as_str().ok_or("Invalid translation language.")?;
    let mut parts=target.split('-');
    let primary=parts.next().unwrap_or("");
    if !(2..=3).contains(&primary.len())||!primary.bytes().all(|b|b.is_ascii_lowercase())||
       matches!(target,"und"|"zxx")||parts.next().is_some_and(|p|p.len()!=2||!p.bytes().all(|b|b.is_ascii_uppercase()))||parts.next().is_some(){
        return Err("Invalid translation language.".into());
    }
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid translation recovery reference.")?;
    if bytes.len()>1024{return Err("Translation recovery request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-translation-recovery"],Some(bytes)))
        .await.map_err(|_|"Translation recovery unavailable.".to_string())?
}

#[tauri::command]
async fn backend_subtitle_editor(payload:serde_json::Value)->Result<serde_json::Value,String>{
    let obj=payload.as_object().ok_or("Invalid subtitle editor request.")?;
    let mode=obj.get("mode").and_then(|v|v.as_str()).ok_or("Invalid subtitle mode.")?;
    let fields=match mode{"open"=>4,"prepare"=>8,"save"=>10,"approve"=>8,_=>return Err("Invalid subtitle mode.".into())};
    if obj.len()!=fields||!["campaign_id","clip_id"].iter().all(|k|obj.get(*k).and_then(|v|v.as_str()).is_some_and(|v|hex_id(v,32))){
        return Err("Invalid subtitle scope.".into());
    }
    let target=obj.get("target_language").and_then(|v|v.as_str()).ok_or("Invalid subtitle language.")?;
    let mut parts=target.split('-');
    let primary=parts.next().unwrap_or("");
    if !(2..=3).contains(&primary.len())||!primary.bytes().all(|b|b.is_ascii_lowercase())||
       matches!(target,"und"|"zxx")||parts.next().is_some_and(|p|p.len()!=2||!p.bytes().all(|b|b.is_ascii_uppercase()))||parts.next().is_some(){
        return Err("Invalid subtitle language.".into());
    }
    if mode!="open"{
        let revision=obj.get("expected_revision").and_then(|v|v.as_u64()).ok_or("Invalid subtitle revision.")?;
        if (if mode=="approve"{revision==0||revision>1000}else{revision>=1000})||
           !obj.get("expected_base_sha256").and_then(|v|v.as_str()).is_some_and(|v|hex_id(v,64))||
           !(if revision==0{obj.get("expected_head_sha256").is_some_and(|v|v.is_null())}
             else{obj.get("expected_head_sha256").and_then(|v|v.as_str()).is_some_and(|v|hex_id(v,64))}){
            return Err("Invalid subtitle revision reference.".into());
        }
    }
    if (mode=="prepare"||mode=="save")&&!obj.get("texts").and_then(|v|v.as_array()).is_some_and(|v|!v.is_empty()&&v.len()<=2000&&
        v.iter().all(|t|t.as_str().is_some_and(|s|!s.trim().is_empty()&&s.chars().count()<=500&&!s.chars().any(|c|c.is_control())))){
        return Err("Invalid subtitle texts.".into());
    }
    if (mode=="save"||mode=="approve")&&obj.get("confirmed").and_then(|v|v.as_bool())!=Some(true){
        return Err("Explicit subtitle confirmation required.".into());
    }
    if mode=="save"&&!obj.get("plan_sha256").and_then(|v|v.as_str()).is_some_and(|v|hex_id(v,64)){
        return Err("Invalid subtitle plan.".into());
    }
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid subtitle editor request.")?;
    if bytes.len()>32768{return Err("Subtitle request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-subtitle-editor"],Some(bytes)))
        .await.map_err(|_|"Subtitle result unavailable; inspect before another write.".to_string())?
}

#[tauri::command]
async fn backend_transcript_quality(payload:serde_json::Value)->Result<serde_json::Value,String>{
    let obj=payload.as_object().ok_or("Invalid transcript quality selection.")?;
    if obj.len()!=3||!["campaign_id","record_id"].iter().all(|k|obj.get(*k).and_then(|v|v.as_str()).is_some_and(|v|hex_id(v,32)))||
       !matches!(obj.get("mode").and_then(|v|v.as_str()),Some("transcript"|"long_run")){
        return Err("Invalid transcript quality selection.".into());
    }
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid transcript quality selection.")?;
    if bytes.len()>512{return Err("Transcript quality request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-transcript-quality"],Some(bytes)))
        .await.map_err(|_|"Transcript quality review unavailable.".to_string())?
}

#[tauri::command]
async fn backend_transcript_inventory(payload:serde_json::Value)->Result<serde_json::Value,String>{
    let obj=payload.as_object().ok_or("Invalid transcript inventory selection.")?;
    if obj.len()!=3||!obj.get("campaign_id").and_then(|v|v.as_str()).is_some_and(|v|hex_id(v,32))||
       !obj.get("page").and_then(|v|v.as_u64()).is_some_and(|v|v<400)||
       !matches!(obj.get("mode").and_then(|v|v.as_str()),Some("transcript"|"long_run")){
        return Err("Invalid transcript inventory selection.".into());
    }
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid transcript inventory selection.")?;
    if bytes.len()>512{return Err("Transcript inventory request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-transcript-inventory"],Some(bytes)))
        .await.map_err(|_|"Transcript inventory unavailable.".to_string())?
}

#[tauri::command]
async fn backend_metadata_import(payload:serde_json::Value)->Result<serde_json::Value,String>{
    let obj=payload.as_object().ok_or("Invalid metadata import selection.")?;
    let mode=obj.get("mode").and_then(|v|v.as_str()).ok_or("Invalid metadata import mode.")?;
    let fields=match mode{"preview"=>8,"apply"=>10,_=>return Err("Invalid metadata import mode.".into())};
    let provider=obj.get("provider").and_then(|v|v.as_str()).ok_or("Invalid metadata provider.")?;
    let safe=|s:&str,n:usize|!s.trim().is_empty()&&s.chars().count()<=n&&!s.chars().any(|c|c.is_control());
    if obj.len()!=fields||!obj.get("campaign_id").and_then(|v|v.as_str()).is_some_and(|v|hex_id(v,32))||
       !matches!(provider,"youtube"|"twitch"|"rss")||
       !obj.get("path").and_then(|v|v.as_str()).is_some_and(|v|safe(v,4096))||
       !obj.get("limit").and_then(|v|v.as_u64()).is_some_and(|v|(1..=100).contains(&v))||
       !(if provider=="rss"{obj.get("feed_id").and_then(|v|v.as_str()).is_some_and(|s|safe(s,200))}
         else{obj.get("feed_id").is_some_and(|v|v.is_null())})||
       !["include","exclude"].iter().all(|k|obj.get(*k).and_then(|v|v.as_array()).is_some_and(|a|a.len()<=20&&a.iter().all(|v|v.as_str().is_some_and(|s|safe(s,100))))){
        return Err("Invalid metadata import selection.".into());
    }
    if mode=="apply"&&(obj.get("confirmed").and_then(|v|v.as_bool())!=Some(true)||
        !obj.get("plan_sha256").and_then(|v|v.as_str()).is_some_and(|v|hex_id(v,64))){
        return Err("Exact import confirmation required.".into());
    }
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid metadata import selection.")?;
    if bytes.len()>16384{return Err("Metadata import request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-metadata-import"],Some(bytes)))
        .await.map_err(|_|"Metadata import result unavailable; inspect before another apply.".to_string())?
}

#[tauri::command]
async fn backend_metadata_import_recovery(payload:serde_json::Value)->Result<serde_json::Value,String>{
    let obj=payload.as_object().ok_or("Invalid metadata recovery reference.")?;
    let provider=obj.get("provider").and_then(|v|v.as_str()).ok_or("Invalid metadata recovery provider.")?;
    let rows=obj.get("items").and_then(|v|v.as_array()).ok_or("Invalid metadata recovery records.")?;
    if obj.len()!=5||!obj.get("campaign_id").and_then(|v|v.as_str()).is_some_and(|v|hex_id(v,32))||
       !matches!(provider,"youtube"|"twitch"|"rss")||
       !["plan_sha256","file_sha256"].iter().all(|k|obj.get(*k).and_then(|v|v.as_str()).is_some_and(|v|hex_id(v,64)))||
       rows.is_empty()||rows.len()>10{
        return Err("Invalid metadata recovery reference.".into());
    }
    let mut seen=std::collections::HashSet::new();
    for row in rows{
        let item=row.as_object().ok_or("Invalid metadata recovery item.")?;
        let id=item.get("source_id").and_then(|v|v.as_str()).ok_or("Invalid metadata recovery identity.")?;
        let linked=item.get("already_linked").and_then(|v|v.as_bool()).ok_or("Invalid metadata recovery association.")?;
        let prior=item.get("prior_sha256").ok_or("Missing metadata prior digest.")?;
        let last=item.get("prior_last_seen").ok_or("Missing metadata prior time.")?;
        if item.len()!=5||id.trim().is_empty()||id.chars().count()>256||id.chars().any(|c|c.is_control())||
           (provider=="rss"&&!hex_id(id,64))||!seen.insert(id)||
           !item.get("entry_sha256").and_then(|v|v.as_str()).is_some_and(|v|hex_id(v,64))||
           !(if prior.is_null(){last.is_null()&&!linked}else{
                prior.as_str().is_some_and(|v|hex_id(v,64))&&last.as_u64().is_some_and(|v|v<=4102444800)
           }){
            return Err("Invalid metadata recovery item.".into());
        }
    }
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid metadata recovery reference.")?;
    if bytes.len()>16384{return Err("Metadata recovery request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-metadata-import-recovery"],Some(bytes)))
        .await.map_err(|_|"Recorded metadata recovery unavailable.".to_string())?
}

#[tauri::command]
async fn backend_branding_recovery(payload:serde_json::Value)->Result<serde_json::Value,String>{
    let obj=payload.as_object().ok_or("Invalid branding recovery reference.")?;
    if obj.len()!=5||!["campaign_id","template_id","revision","sha256","plan_sha256"].iter().all(|k|obj.contains_key(*k))||
       !["campaign_id","template_id"].iter().all(|k|obj[*k].as_str().is_some_and(|s|hex_id(s,32)))||
       !["sha256","plan_sha256"].iter().all(|k|obj[*k].as_str().is_some_and(|s|hex_id(s,64)))||
       !obj["revision"].as_u64().is_some_and(|v|(1..=10000).contains(&v)){
        return Err("Invalid branding recovery reference.".into());
    }
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid branding recovery reference.")?;
    if bytes.len()>1024{return Err("Branding recovery request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-branding-recovery"],Some(bytes)))
        .await.map_err(|_|"Branding recovery unavailable.".to_string())?
}

#[tauri::command]
async fn backend_branding_editor(payload:serde_json::Value)->Result<serde_json::Value,String>{
    let obj=payload.as_object().ok_or("Invalid branding editor request.")?;
    let mode=obj.get("mode").and_then(|v|v.as_str()).ok_or("Invalid branding operation.")?;
    let fields:&[&str]=match mode{
        "prepare"=>&["mode","campaign_id","template_id","expected_revision","expected_head_sha256","name","font","color","caption_style"],
        "save"=>&["mode","campaign_id","template_id","expected_revision","expected_head_sha256","name","font","color","caption_style","confirmed","plan_sha256"],
        _=>return Err("Invalid branding operation.".into()),
    };
    if obj.len()!=fields.len()||!fields.iter().all(|k|obj.contains_key(*k))||
       !["campaign_id","template_id"].iter().all(|k|obj[*k].as_str().is_some_and(|s|hex_id(s,32))){
        return Err("Invalid branding scope or fields.".into());
    }
    let rev=obj["expected_revision"].as_u64().ok_or("Invalid branding revision.")?;
    if rev>=10000||!(if rev==0{obj["expected_head_sha256"].is_null()}else{obj["expected_head_sha256"].as_str().is_some_and(|s|hex_id(s,64))})||
       !obj["name"].as_str().is_some_and(|s|(1..=64).contains(&s.len())&&!s.trim().is_empty()&&s.bytes().all(|b|b.is_ascii_alphanumeric()||matches!(b,b' '|b'_'|b'-')))||
       !matches!(obj["font"].as_str(),Some("sans"|"serif"|"mono"))||
       !matches!(obj["caption_style"].as_str(),Some("outline"|"box"|"word-highlight"|"word-pop"))||
       !obj["color"].as_str().is_some_and(|s|s.len()==7&&s.starts_with('#')&&s.as_bytes()[1..].iter().all(|b|b.is_ascii_digit()||(b'A'..=b'F').contains(b))){
        return Err("Invalid branding revision or settings.".into());
    }
    if mode=="save"&&(obj["confirmed"].as_bool()!=Some(true)||!obj["plan_sha256"].as_str().is_some_and(|s|hex_id(s,64))){
        return Err("Explicit exact branding confirmation required.".into());
    }
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid branding editor request.")?;
    if bytes.len()>2048{return Err("Branding editor request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-branding-editor"],Some(bytes)))
        .await.map_err(|_|"Branding editor result unavailable; inspect before another write.".to_string())?
}

#[tauri::command]
async fn backend_learning_recovery(payload:serde_json::Value)->Result<serde_json::Value,String>{
    let obj=payload.as_object().ok_or("Invalid synthetic learning recovery reference.")?;
    let keys=["campaign_id","revision","semantic","action","evidence_sha256","review_sha256","reviewed_at","previous_head"];
    if obj.len()!=keys.len()||!keys.iter().all(|k|obj.contains_key(*k))||
       !obj["campaign_id"].as_str().is_some_and(|v|hex_id(v,32))||
       !["evidence_sha256","review_sha256"].iter().all(|k|obj[*k].as_str().is_some_and(|v|hex_id(v,64)))||
       !obj["revision"].as_u64().is_some_and(|v|(1..=1000).contains(&v))||
       !obj["semantic"].as_u64().is_some_and(|v|v<=100&&v%5==0)||
       !obj["reviewed_at"].as_u64().is_some_and(|v|v<=4102444800)||
       !matches!(obj["action"].as_str(),Some("apply"|"reset")){
        return Err("Invalid synthetic learning recovery reference.".into());
    }
    let revision=obj["revision"].as_u64().unwrap_or(0);
    let semantic=obj["semantic"].as_u64().unwrap_or(101);
    let reviewed=obj["reviewed_at"].as_u64().unwrap_or(0);
    let empty="44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a";
    let baseline=if revision==1{
        if !obj["previous_head"].is_null(){return Err("Invalid initial learning reference.".into());}
        40
    }else{
        let p=obj["previous_head"].as_object().ok_or("Invalid previous learning reference.")?;
        let fields=["revision","semantic","heuristic","action","created_at","evidence_sha256"];
        if p.len()!=fields.len()||!fields.iter().all(|k|p.contains_key(*k))||
           p["revision"].as_u64()!=Some(revision-1)||
           !p["semantic"].as_u64().is_some_and(|v|v<=100&&v%5==0&&p["heuristic"].as_u64()==Some(100-v))||
           !p["created_at"].as_u64().is_some_and(|v|v<=reviewed)||
           !p["evidence_sha256"].as_str().is_some_and(|v|hex_id(v,64)){
            return Err("Invalid previous learning reference.".into());
        }
        let s=p["semantic"].as_u64().unwrap_or(101);
        match p["action"].as_str(){
            Some("reset") if s==40&&p["evidence_sha256"].as_str()==Some(empty)=>{},
            Some("apply") if p["evidence_sha256"].as_str()!=Some(empty)&&(revision!=2||s.abs_diff(40)==5)=>{},
            _=>return Err("Invalid previous learning action.".into())
        }
        s
    };
    match obj["action"].as_str(){
        Some("reset") if semantic==40&&obj["evidence_sha256"].as_str()==Some(empty)=>{},
        Some("apply") if semantic.abs_diff(baseline)==5&&obj["evidence_sha256"].as_str()!=Some(empty)=>{},
        _=>return Err("Invalid expected learning action.".into())
    }
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid learning recovery reference.")?;
    if bytes.len()>2048{return Err("Learning recovery request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-learning-recovery"],Some(bytes)))
        .await.map_err(|_|"Synthetic learning recovery observation unavailable.".to_string())?
}

#[tauri::command]
async fn backend_learning_change(payload:serde_json::Value)->Result<serde_json::Value,String>{
    let obj=payload.as_object().ok_or("Invalid synthetic learning change selection.")?;
    if !obj.get("campaign_id").and_then(|v|v.as_str()).is_some_and(|v|hex_id(v,32))||
       !obj.get("expected_revision").and_then(|v|v.as_u64()).is_some_and(|v|v<1000)||
       !obj.get("expected_semantic").and_then(|v|v.as_u64()).is_some_and(|v|v<=100&&v%5==0){
        return Err("Invalid synthetic learning change reference.".into());
    }
    let mode=obj.get("mode").and_then(|v|v.as_str()).ok_or("Invalid learning change mode.")?;
    match mode{
        "prepare_reset" if obj.len()==4=>{},
        "apply" if obj.len()==8&&obj.get("confirmed").and_then(|v|v.as_bool())==Some(true)&&
          matches!(obj.get("fixture_id").and_then(|v|v.as_str()),Some("semantic_gain_v1"|"heuristic_gain_v1"|"flat_scores_v1"|"holdout_conflict_v1"|"insufficient_samples_v1"))&&
          ["proposal_sha256","evidence_sha256"].iter().all(|k|obj.get(*k).and_then(|v|v.as_str()).is_some_and(|v|hex_id(v,64)))=>{},
        "reset" if obj.len()==6&&obj.get("confirmed").and_then(|v|v.as_bool())==Some(true)&&
          obj.get("plan_sha256").and_then(|v|v.as_str()).is_some_and(|v|hex_id(v,64))=>{},
        _=>return Err("Exact synthetic learning change confirmation required.".into())
    }
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid learning change selection.")?;
    if bytes.len()>2048{return Err("Learning change request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-learning-change"],Some(bytes)))
        .await.map_err(|_|"Synthetic learning change result unavailable; inspect before retrying.".to_string())?
}

#[tauri::command]
async fn backend_learning_proposal(payload:serde_json::Value)->Result<serde_json::Value,String>{
    let obj=payload.as_object().ok_or("Invalid synthetic learning proposal selection.")?;
    if obj.len()!=4||!obj.get("campaign_id").and_then(|v|v.as_str()).is_some_and(|v|hex_id(v,32))||
       !obj.get("expected_revision").and_then(|v|v.as_u64()).is_some_and(|v|v<=1000)||
       !obj.get("expected_semantic").and_then(|v|v.as_u64()).is_some_and(|v|v<=100&&v%5==0)||
       !matches!(obj.get("fixture_id").and_then(|v|v.as_str()),Some("semantic_gain_v1"|"heuristic_gain_v1"|"flat_scores_v1"|"holdout_conflict_v1"|"insufficient_samples_v1")){
        return Err("Invalid synthetic learning proposal reference.".into());
    }
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid learning proposal selection.")?;
    if bytes.len()>1024{return Err("Learning proposal request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-learning-proposal"],Some(bytes)))
        .await.map_err(|_|"Synthetic learning proposal unavailable.".to_string())?
}

#[tauri::command]
async fn backend_learning_inventory(payload:serde_json::Value)->Result<serde_json::Value,String>{
    let obj=payload.as_object().ok_or("Invalid learning inventory selection.")?;
    if obj.len()!=2||!obj.get("campaign_id").and_then(|v|v.as_str()).is_some_and(|v|hex_id(v,32))||
       !obj.get("page").and_then(|v|v.as_u64()).is_some_and(|v|v<=39){
        return Err("Invalid learning inventory selection.".into());
    }
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid learning inventory selection.")?;
    if bytes.len()>512{return Err("Learning inventory request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-learning-inventory"],Some(bytes)))
        .await.map_err(|_|"Recorded learning inventory unavailable.".to_string())?
}

#[tauri::command]
async fn backend_branding_inventory(payload:serde_json::Value)->Result<serde_json::Value,String>{
    let obj=payload.as_object().ok_or("Invalid branding inventory selection.")?;
    if obj.len()!=2||!obj.get("campaign_id").and_then(|v|v.as_str()).is_some_and(|v|hex_id(v,32))||
       !obj.get("page").and_then(|v|v.as_u64()).is_some_and(|v|v<=40000){
        return Err("Invalid branding inventory selection.".into());
    }
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid branding inventory selection.")?;
    if bytes.len()>512{return Err("Branding inventory request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-branding-inventory"],Some(bytes)))
        .await.map_err(|_|"Recorded branding inventory unavailable.".to_string())?
}

#[tauri::command]
async fn backend_metadata_library(payload:serde_json::Value)->Result<serde_json::Value,String>{
    let obj=payload.as_object().ok_or("Invalid metadata library selection.")?;
    let safe=|s:&str,n:usize|s.chars().count()<=n&&!s.chars().any(|c|c.is_control());
    if !obj.get("campaign_id").and_then(|v|v.as_str()).is_some_and(|v|hex_id(v,32))||
       !matches!(obj.get("provider").and_then(|v|v.as_str()),Some("all"|"youtube"|"twitch"|"rss")){
        return Err("Invalid metadata library scope.".into());
    }
    match obj.get("mode").and_then(|v|v.as_str()){
        Some("inventory") if obj.len()==6&&obj.get("page").and_then(|v|v.as_u64()).is_some_and(|v|v<=40000)&&
          obj.get("creator").and_then(|v|v.as_str()).is_some_and(|s|safe(s,512))&&
          obj.get("search").and_then(|v|v.as_str()).is_some_and(|s|safe(s,100))=>{},
        Some("retention") if obj.len()==4&&obj.get("before").and_then(|v|v.as_u64()).is_some_and(|v|v<=4102444800)=>{},
        _=>return Err("Invalid metadata library selection.".into())
    }
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid metadata library selection.")?;
    if bytes.len()>8192{return Err("Metadata library request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-metadata-library"],Some(bytes)))
        .await.map_err(|_|"Recorded metadata library unavailable.".to_string())?
}

#[tauri::command]
async fn backend_timeline_editor(payload:serde_json::Value)->Result<serde_json::Value,String>{
    let obj=payload.as_object().ok_or("Invalid timeline selection.")?;
    let mode=obj.get("mode").and_then(|v|v.as_str()).ok_or("Invalid timeline mode.")?;
    let fields=match mode{"open"=>3,"prepare"=>7,"save"=>9,_=>return Err("Invalid timeline mode.".into())};
    if obj.len()!=fields||!["campaign_id","candidate_id"].iter().all(|k|
        obj.get(*k).and_then(|v|v.as_str()).is_some_and(|s|hex_id(s,32))){
        return Err("Invalid timeline scope.".into());
    }
    if mode!="open"{
        let rev=obj.get("expected_revision").and_then(|v|v.as_u64()).filter(|v|*v<10000).ok_or("Invalid timeline revision.")?;
        let head=obj.get("expected_head_sha256").ok_or("Missing timeline head.")?;
        if !(if rev==0{head.is_null()}else{head.as_str().is_some_and(|s|hex_id(s,64))})||
           !obj.get("expected_base_sha256").and_then(|v|v.as_str()).is_some_and(|s|hex_id(s,64)){
            return Err("Invalid timeline reference.".into());
        }
        let d=obj.get("decision").and_then(|v|v.as_object()).ok_or("Invalid timeline decision.")?;
        let start=d.get("start_ms").and_then(|v|v.as_u64()).ok_or("Invalid start.")?;
        let end=d.get("end_ms").and_then(|v|v.as_u64()).ok_or("Invalid end.")?;
        let id=d.get("crop_plan_id").ok_or("Missing crop identity.")?;
        let digest=d.get("crop_plan_sha256").ok_or("Missing crop digest.")?;
        let frames=d.get("keyframes").and_then(|v|v.as_array()).ok_or("Invalid keyframes.")?;
        if d.len()!=5||end>600000||start>end||end-start<1000||frames.len()>120||
           !(if id.is_null(){digest.is_null()&&frames.is_empty()}else{
             id.as_str().is_some_and(|s|!s.trim().is_empty()&&s.chars().count()<=128&&!s.chars().any(|c|c.is_control()))&&
             digest.as_str().is_some_and(|s|hex_id(s,64))&&!frames.is_empty()}){
            return Err("Invalid timeline decision.".into());
        }
        let mut previous=None;
        for frame in frames{
            let row=frame.as_object().ok_or("Invalid keyframe.")?;
            let t=row.get("time_ms").and_then(|v|v.as_u64()).ok_or("Invalid keyframe time.")?;
            if row.len()!=3||t>=end-start||previous.map_or(t!=0,|p|p>=t)||
              !["x","y"].iter().all(|k|row.get(*k).and_then(|v|v.as_u64()).is_some_and(|v|v<=16384&&v%2==0)){
                return Err("Invalid keyframe.".into());
            }
            previous=Some(t);
        }
    }
    if mode=="save"&&(obj.get("confirmed").and_then(|v|v.as_bool())!=Some(true)||
        !obj.get("plan_sha256").and_then(|v|v.as_str()).is_some_and(|v|hex_id(v,64))){
        return Err("Exact timeline confirmation required.".into());
    }
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid timeline request.")?;
    if bytes.len()>16384{return Err("Timeline request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-timeline-editor"],Some(bytes)))
        .await.map_err(|_|"Timeline result unavailable; inspect before saving again.".to_string())?
}

#[tauri::command]
async fn backend_caption_editor(payload:serde_json::Value)->Result<serde_json::Value,String>{
    let obj=payload.as_object().ok_or("Invalid caption editor request.")?;
    let mode=obj.get("mode").and_then(|v|v.as_str()).ok_or("Invalid caption operation.")?;
    let fields:&[&str]=match mode{
        "open"=>&["mode","campaign_id","candidate_id","caption_mode"],
        "prepare"=>&["mode","campaign_id","candidate_id","caption_mode","expected_revision","expected_head_sha256","expected_base_sha256","expected_approved_at","cues"],
        "save"=>&["mode","campaign_id","candidate_id","caption_mode","expected_revision","expected_head_sha256","expected_base_sha256","expected_approved_at","cues","confirmed","plan_sha256"],
        "approve"=>&["mode","campaign_id","candidate_id","expected_revision","expected_head_sha256","expected_base_sha256","expected_approved_at","confirmed"],
        _=>return Err("Invalid caption operation.".into()),
    };
    if obj.len()!=fields.len()||!fields.iter().all(|k|obj.contains_key(*k))||
       !["campaign_id","candidate_id"].iter().all(|k|obj.get(*k).and_then(|v|v.as_str()).is_some_and(|s|hex_id(s,32))){
        return Err("Invalid caption scope or fields.".into());
    }
    if mode!="approve"&&!matches!(obj.get("caption_mode").and_then(|v|v.as_str()),Some("segments"|"words")){
        return Err("Invalid caption mode.".into());
    }
    if mode!="open"{
        let rev=obj.get("expected_revision").and_then(|v|v.as_u64()).ok_or("Invalid caption revision.")?;
        let head=obj.get("expected_head_sha256").ok_or("Missing caption head.")?;
        let approved=obj.get("expected_approved_at").ok_or("Missing caption approval reference.")?;
        if rev>10000||(mode!="approve"&&rev==10000)||
           !(if rev==0{head.is_null()&&approved.is_null()}else{head.as_str().is_some_and(|s|hex_id(s,64))})||
           !obj.get("expected_base_sha256").and_then(|v|v.as_str()).is_some_and(|s|hex_id(s,64))||
           !(approved.is_null()||approved.as_u64().is_some_and(|v|v<=4102444800))||
           (mode=="approve"&&(rev==0||!approved.is_null())){
            return Err("Invalid caption revision reference.".into());
        }
    }
    if matches!(mode,"prepare"|"save"){
        let cues=obj.get("cues").and_then(|v|v.as_array()).ok_or("Invalid caption cues.")?;
        if cues.is_empty()||cues.len()>100{return Err("Invalid caption cue count.".into());}
        let mut previous=0;
        for cue in cues{
            let c=cue.as_object().ok_or("Invalid caption cue.")?;
            let start=c.get("start_ms").and_then(|v|v.as_u64()).ok_or("Invalid caption start.")?;
            let end=c.get("end_ms").and_then(|v|v.as_u64()).ok_or("Invalid caption end.")?;
            if c.len()!=3||start<previous||end<=start||end>120000||
               !c.get("text").and_then(|v|v.as_str()).is_some_and(|s|!s.trim().is_empty()&&s.chars().count()<=500&&!s.chars().any(|c|c.is_control())){
                return Err("Invalid caption cue.".into());
            }
            previous=end;
        }
    }
    if matches!(mode,"save"|"approve")&&obj.get("confirmed").and_then(|v|v.as_bool())!=Some(true){
        return Err("Explicit caption confirmation required.".into());
    }
    if mode=="save"&&!obj.get("plan_sha256").and_then(|v|v.as_str()).is_some_and(|s|hex_id(s,64)){
        return Err("Exact caption plan required.".into());
    }
    // Python independently enforces Unicode, actual duration, eligibility and transaction fences.
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid caption editor request.")?;
    if bytes.len()>32768{return Err("Caption request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-caption-editor"],Some(bytes)))
        .await.map_err(|_|"Caption result unavailable; inspect before another write.".to_string())?
}

#[tauri::command]
async fn backend_caption_recovery(payload:serde_json::Value)->Result<serde_json::Value,String>{
    let obj=payload.as_object().ok_or("Invalid caption recovery reference.")?;
    if obj.len()!=7||!["campaign_id","candidate_id","operation","revision","sha256","base_sha256","plan_sha256"].iter().all(|k|obj.contains_key(*k))||
       !["campaign_id","candidate_id"].iter().all(|k|obj[*k].as_str().is_some_and(|s|hex_id(s,32)))||
       !["sha256","base_sha256"].iter().all(|k|obj[*k].as_str().is_some_and(|s|hex_id(s,64)))||
       !obj["revision"].as_u64().is_some_and(|v|(1..=10000).contains(&v)){
        return Err("Invalid caption recovery reference.".into());
    }
    match obj["operation"].as_str(){
        Some("save") if obj["plan_sha256"].as_str().is_some_and(|s|hex_id(s,64))=>{},
        Some("approve") if obj["plan_sha256"].is_null()=>{},
        _=>return Err("Invalid caption recovery operation.".into()),
    }
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid caption recovery reference.")?;
    if bytes.len()>1024{return Err("Caption recovery request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-caption-recovery"],Some(bytes)))
        .await.map_err(|_|"Caption recovery unavailable.".to_string())?
}

#[tauri::command]
async fn backend_timeline_recovery(payload:serde_json::Value)->Result<serde_json::Value,String>{
    let obj=payload.as_object().ok_or("Invalid timeline recovery reference.")?;
    if obj.len()!=6||!["campaign_id","candidate_id"].iter().all(|k|obj.get(*k).and_then(|v|v.as_str()).is_some_and(|s|hex_id(s,32)))||
       !["sha256","base_sha256","plan_sha256"].iter().all(|k|obj.get(*k).and_then(|v|v.as_str()).is_some_and(|s|hex_id(s,64)))||
       !obj.get("revision").and_then(|v|v.as_u64()).is_some_and(|v|(1..=10000).contains(&v)){
        return Err("Invalid timeline recovery reference.".into());
    }
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid timeline recovery reference.")?;
    if bytes.len()>1024{return Err("Timeline recovery request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-timeline-recovery"],Some(bytes)))
        .await.map_err(|_|"Timeline recovery unavailable.".to_string())?
}

#[tauri::command]
async fn backend_draft_recovery(payload:serde_json::Value)->Result<serde_json::Value,String>{
    let obj=payload.as_object().ok_or("Invalid draft recovery reference.")?;
    if obj.len()!=6||!["campaign_id","clip_id","account_id"].iter().all(|k|obj.get(*k).and_then(|v|v.as_str()).is_some_and(|v|hex_id(v,32)))||
       !["metadata_sha256","export_provenance_sha256"].iter().all(|k|obj.get(*k).and_then(|v|v.as_str()).is_some_and(|v|hex_id(v,64)))||
       !matches!(obj.get("platform").and_then(|v|v.as_str()),Some("youtube"|"instagram"|"facebook"|"tiktok"|"snapchat")){
        return Err("Invalid draft recovery reference.".into());
    }
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid draft recovery reference.")?;
    if bytes.len()>1024{return Err("Draft recovery request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-draft-recovery"],Some(bytes)))
        .await.map_err(|_|"Draft recovery unavailable.".to_string())?
}

#[tauri::command]
async fn backend_export_compatibility(payload:serde_json::Value)->Result<serde_json::Value,String>{
    let obj=payload.as_object().ok_or("Invalid export compatibility request.")?;
    if obj.len()!=4||!["campaign_id","draft_id","draft_sha256","preset"].iter().all(|k|obj.contains_key(*k))||
       !obj["campaign_id"].as_str().is_some_and(|v|hex_id(v,32))||!obj["draft_id"].as_str().is_some_and(|v|hex_id(v,32))||
       !obj["draft_sha256"].as_str().is_some_and(|v|hex_id(v,64)){return Err("Invalid draft reference.".into());}
    let p=obj["preset"].as_object().ok_or("Invalid fixture preset.")?;
    if p.len()!=9||!["schema_version","platform","aspect","min_duration_ms","max_duration_ms","max_title_chars","max_description_chars","max_caption_chars","cover_required"].iter().all(|k|p.contains_key(*k)){
        return Err("Invalid fixture preset fields.".into());
    }
    let (title,description)=match p["platform"].as_str(){
        Some("youtube")=>(100,5000),Some("instagram"|"facebook"|"tiktok")=>(100,2200),Some("snapchat")=>(80,250),
        _=>return Err("Invalid fixture platform.".into()),
    };
    let within=|key:&str,lo:u64,hi:u64|p[key].as_u64().is_some_and(|v|(lo..=hi).contains(&v));
    if p["schema_version"].as_u64()!=Some(1)||!matches!(p["aspect"].as_str(),Some("9:16"|"16:9"|"1:1"|"4:5"))||
       !within("min_duration_ms",1000,120000)||!within("max_duration_ms",1000,120000)||
       p["min_duration_ms"].as_u64()>p["max_duration_ms"].as_u64()||!within("max_title_chars",1,title)||
       !within("max_description_chars",0,description)||!within("max_caption_chars",1,500)||!p["cover_required"].is_boolean(){
        return Err("Invalid fixture preset limits.".into());
    }
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid export compatibility request.")?;
    if bytes.len()>2048{return Err("Export compatibility request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-export-compatibility"],Some(bytes)))
        .await.map_err(|_|"Export compatibility unavailable.".to_string())?
}

#[tauri::command]
async fn backend_mock_draft_preview(campaign_id:String,draft_id:String)->Result<serde_json::Value,String>{
    if !hex_id(&campaign_id,32)||!hex_id(&draft_id,32){return Err("Invalid draft identifier.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend(&["mock-draft-preview",&campaign_id,&draft_id]))
        .await.map_err(|_|"Mock draft preview unavailable.".to_string())?
}

#[tauri::command]
async fn backend_analytics(campaign_id:String,compare:Option<String>,start_day:u64,end_day:u64)->Result<serde_json::Value,String>{
    if !hex_id(&campaign_id,32)||compare.as_ref().is_some_and(|v|!hex_id(v,32)||v==&campaign_id)||
       end_day>4102358400||start_day%86400!=0||end_day%86400!=0||end_day<=start_day||end_day-start_day>31*86400{
        return Err("Invalid analytics selection.".into());
    }
    tauri::async_runtime::spawn_blocking(move||{
        let start=start_day.to_string();let end=end_day.to_string();
        let mut args=vec!["synthetic-dashboard",campaign_id.as_str(),"--start-day",start.as_str(),"--end-day",end.as_str()];
        if let Some(ref c)=compare{args.extend(["--compare",c.as_str()]);}
        run_backend(&args)
    }).await.map_err(|_|"Analytics unavailable.".to_string())?
}

#[tauri::command]
async fn backend_cost_report(payload:serde_json::Value)->Result<serde_json::Value,String>{
    let obj=payload.as_object().ok_or("Invalid cost report request.")?;
    if obj.len()!=5||!["campaign_id","start_utc","end_utc","mode","assumptions"].iter().all(|k|obj.contains_key(*k)){
        return Err("Invalid cost report fields.".into());
    }
    let cid=obj["campaign_id"].as_str().ok_or("Invalid campaign.")?;
    let start=obj["start_utc"].as_u64().ok_or("Invalid start.")?;
    let end=obj["end_utc"].as_u64().ok_or("Invalid end.")?;
    if !hex_id(cid,32)||end>4102444800||end<=start||end-start>31*86400{
        return Err("Invalid cost report selection.".into());
    }
    match obj["mode"].as_str(){
        Some("none"|"saved") if obj["assumptions"].is_null()=>{},
        Some("inline") if obj["assumptions"].is_object()=>{},
        _=>return Err("Invalid cost scenario.".into()),
    }
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid cost report request.")?;
    if bytes.len()>2048{return Err("Cost report request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-cost-report"],Some(bytes)))
        .await.map_err(|_|"Cost report unavailable.".to_string())?
}

#[tauri::command]
async fn backend_maintenance_review(payload:serde_json::Value)->Result<serde_json::Value,String>{
    let obj=payload.as_object().ok_or("Invalid diagnostic request.")?;
    if obj.len()!=2||!["mode","before_utc"].iter().all(|k|obj.contains_key(*k)){
        return Err("Invalid diagnostic fields.".into());
    }
    match obj["mode"].as_str(){
        Some("health"|"plans") if obj["before_utc"].is_null()=>{},
        Some("retention") if obj["before_utc"].as_u64().is_some_and(|v|v<=4102444800)=>{},
        _=>return Err("Invalid diagnostic selection.".into()),
    }
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid diagnostic request.")?;
    if bytes.len()>512{return Err("Diagnostic request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-maintenance-review"],Some(bytes)))
        .await.map_err(|_|"Diagnostic unavailable.".to_string())?
}

#[tauri::command]
async fn backend_schedule_review(payload:serde_json::Value)->Result<serde_json::Value,String>{
    let obj=payload.as_object().ok_or("Invalid schedule review.")?;
    if obj.len()!=3||!["mode","campaign_id","page"].iter().all(|k|obj.contains_key(*k)){
        return Err("Invalid schedule review fields.".into());
    }
    let cid=obj["campaign_id"].as_str().ok_or("Invalid campaign.")?;
    let page=obj["page"].as_u64().ok_or("Invalid page.")?;
    if !hex_id(cid,32)||page>=40||!(obj["mode"].as_str()==Some("calendar")||
        obj["mode"].as_str()==Some("scheduler")&&page==0){
        return Err("Invalid schedule review selection.".into());
    }
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid schedule review.")?;
    if bytes.len()>512{return Err("Schedule review too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-schedule-review"],Some(bytes)))
        .await.map_err(|_|"Schedule review unavailable.".to_string())?
}

#[tauri::command]
async fn backend_clip_review(payload:serde_json::Value)->Result<serde_json::Value,String>{
    let obj=payload.as_object().ok_or("Invalid clip review.")?;
    if obj.len()!=4||!["mode","campaign_id","target_id","options"].iter().all(|k|obj.contains_key(*k)){
        return Err("Invalid clip review fields.".into());
    }
    if !obj["campaign_id"].as_str().is_some_and(|v|hex_id(v,32))||
       !obj["target_id"].as_str().is_some_and(|v|hex_id(v,32))||
       !matches!(obj["mode"].as_str(),Some("timeline"|"composition"|"export"|"references"))||
       !obj["options"].is_object(){return Err("Invalid clip review selection.".into());}
    if obj["mode"].as_str()==Some("references")&&!obj["options"].as_object().is_some_and(|v|v.is_empty()){
        return Err("Reference lookup accepts no options.".into());
    }
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid clip review.")?;
    if bytes.len()>2048{return Err("Clip review too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-clip-review"],Some(bytes)))
        .await.map_err(|_|"Clip review unavailable.".to_string())?
}

#[tauri::command]
async fn backend_backup_preview(payload:serde_json::Value)->Result<serde_json::Value,String>{
    let obj=payload.as_object().ok_or("Invalid backup preview request.")?;
    if obj.len()!=4||!["mode","destination","source","trusted_source"].iter().all(|k|obj.contains_key(*k)){
        return Err("Invalid backup preview fields.".into());
    }
    let valid_path=|v:&serde_json::Value|v.as_str().is_some_and(|p|
        !p.is_empty()&&p.len()<=16384&&!p.chars().any(char::is_control)
        &&PathBuf::from(p).is_absolute());
    if !valid_path(&obj["destination"]){return Err("Invalid destination.".into());}
    match obj["mode"].as_str(){
        Some("backup") if obj["source"].is_null()&&obj["trusted_source"].as_bool()==Some(false)=>{},
        Some("restore") if valid_path(&obj["source"])&&obj["trusted_source"].as_bool()==Some(true)=>{},
        _=>return Err("Invalid backup preview mode or trust confirmation.".into()),
    }
    let bytes=serde_json::to_vec(&payload).map_err(|_|"Invalid backup preview request.")?;
    if bytes.len()>16384{return Err("Backup preview request too large.".into());}
    tauri::async_runtime::spawn_blocking(move||run_backend_input(&["desktop-backup-preview"],Some(bytes)))
        .await.map_err(|_|"Backup preview unavailable.".to_string())?
}

#[tauri::command]
async fn backend_setup_diagnostics()->Result<serde_json::Value,String>{
    tauri::async_runtime::spawn_blocking(||run_backend(&["setup-diagnostics"]))
        .await.map_err(|_|"Setup diagnostics unavailable.".to_string())?
}

fn main() {
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![backend_status, backend_campaign_state, backend_campaign_detail, backend_campaign_save, backend_tasks, backend_queue_inspection, backend_long_run_history, backend_attempt_evidence, backend_execution_observations, backend_long_highlight_review, backend_long_proposal_preflight, backend_long_clip_lineage, backend_advisory_lineage_history, backend_advisory_lineage_save, backend_advisory_lineage_lookup, backend_advisory_caption_compatibility, backend_advisory_draft_prepare, backend_advisory_draft_save, backend_advisory_draft_history, backend_advisory_draft_lookup, backend_advisory_draft_replay, backend_advisory_caption_page, backend_advisory_caption_correction_preview, backend_advisory_caption_revision_prepare, backend_advisory_caption_revision_save, backend_advisory_caption_revision_history, backend_advisory_caption_revision_lookup, backend_advisory_caption_revision_replay, backend_advisory_caption_removal_preview, backend_advisory_caption_removal_confirmed, backend_advisory_caption_removal_receipt, backend_advisory_conversion_review, backend_task_control, backend_library, backend_library_preview, backend_library_review, backend_library_verify, backend_permission_detail, backend_permission_check, backend_permission_change, backend_discovery_folders, backend_discovery_detail, backend_discovery_save, backend_discovery_history, backend_discovery_scan, backend_discovery_jobs, backend_discovery_cancel, backend_source_audit, backend_inspection_history, backend_models_list, backend_resources, backend_resources_save, backend_workflows, backend_workflow_save, backend_activity, backend_mock_accounts, backend_mock_account_change, backend_draft_inventory, backend_draft_review, backend_export_inventory, backend_draft_create, backend_slot_reservation, backend_slot_recovery, backend_attempt_detail, backend_metadata_editor, backend_journal_recovery, backend_metadata_recovery, backend_subtitle_editor, backend_translation_recovery, backend_subtitle_sidecar, backend_subtitle_export, backend_subtitle_recovery, backend_learning_inventory, backend_learning_proposal, backend_learning_change, backend_learning_recovery, backend_transcript_quality, backend_transcript_inventory, backend_metadata_import, backend_metadata_import_recovery, backend_metadata_library, backend_branding_inventory, backend_branding_editor, backend_branding_recovery, backend_timeline_editor, backend_timeline_recovery, backend_caption_editor, backend_caption_recovery, backend_draft_recovery, backend_export_compatibility, backend_mock_draft_preview, backend_analytics, backend_cost_report, backend_maintenance_review, backend_schedule_review, backend_clip_review, backend_backup_preview, backend_setup_diagnostics])
        .run(tauri::generate_context!())
        .expect("ClipLard desktop runtime failed");
}
