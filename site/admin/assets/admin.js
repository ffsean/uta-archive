(() => {
  'use strict';
  const $ = (id) => document.getElementById(id);
  let token = '';
  let channels = [];
  let busy = false;
  const api = 'https://api.github.com';
  const workflow = 'admin-config.yml';
  const pipelineWorkflow = 'uta-archive-pipeline.yml';
  const reviewWorkflow = 'review-pending.yml';
  const aliasWorkflow = 'alias-admin.yml';
  let aliases = [];
  let pendingRecords = [];

  function notify(message, error = false) {
    const box = $('notice'); box.textContent = message; box.className = error ? 'notice error' : 'notice';
  }
  function repoInfo() {
    const owner = $('owner').value.trim();
    const repo = $('repo').value.trim();
    const branch = $('branch').value.trim() || 'main';
    if (!/^[A-Za-z0-9-]+$/.test(owner) || !/^[A-Za-z0-9_.-]+$/.test(repo) || !branch) throw new Error('請填寫正確的 GitHub 帳號、Repository 與分支。');
    return { owner, repo, branch };
  }
  async function gh(path, options = {}) {
    const response = await fetch(`${api}${path}`, { ...options, headers: {
      Accept: 'application/vnd.github+json', Authorization: `Bearer ${token}`,
      'X-GitHub-Api-Version': '2022-11-28', ...(options.headers || {})
    }});
    if (!response.ok) {
      let detail = ''; try { const body = await response.json(); detail = body.message || ''; } catch (_) {}
      throw new Error(`GitHub API ${response.status}${detail ? `：${detail}` : ''}`);
    }
    return response.status === 204 ? null : response.json();
  }
  function setUnlocked(on) {
    ['add-channel','save-channels','refresh-runs','run-pipeline','refresh-pending','save-alias','refresh-aliases','alias-search'].forEach(id => $(id).disabled = !on);
    $('unlock').disabled = on; $('lock').disabled = !on;
    $('connection-state').textContent = on ? '已解鎖' : '尚未解鎖';
    $('pat').value = '';
  }
  function extractId(value, kind) {
    const raw = value.trim();
    if (!raw) throw new Error('來源 ID 不可空白。');
    let id = raw;
    if (/^https?:\/\//i.test(raw)) {
      let url; try { url = new URL(raw); } catch (_) { throw new Error(`無法解析網址：${raw}`); }
      if (!/(^|\.)youtube\.com$|(^|\.)youtu\.be$/.test(url.hostname)) throw new Error('只接受 YouTube 網址。');
      if (kind === 'playlist') id = url.searchParams.get('list') || '';
      else {
        const parts = url.pathname.split('/').filter(Boolean);
        id = parts[0] === 'channel' ? parts[1] : '';
      }
    }
    const pattern = kind === 'channel' ? /^UC[A-Za-z0-9_-]{20,}$/ : /^PL[A-Za-z0-9_-]{20,}$/;
    if (!pattern.test(id)) throw new Error(`${kind === 'channel' ? '頻道' : '播放清單'} ID 格式不正確：${id}`);
    return id;
  }
  function renderRows() {
    const body = $('channel-rows'); body.replaceChildren();
    if (!channels.length) {
      const tr = document.createElement('tr'); tr.className = 'empty'; const td = document.createElement('td'); td.colSpan = 4; td.textContent = '目前沒有掃描來源。按「新增來源」加入。'; tr.append(td); body.append(tr);
    }
    channels.forEach((item, index) => {
      const fragment = $('row-template').content.cloneNode(true);
      const tr = fragment.querySelector('tr');
      const kind = item._kind || (Object.prototype.hasOwnProperty.call(item, 'channel_id') ? 'channel' : 'playlist');
      const source = item.channel_id || item.playlist_id || '';
      tr.querySelector('.kind').value = kind;
      tr.querySelector('.source-id').value = source;
      tr.querySelector('.source-name').value = item.name || '';
      tr.querySelector('.kind').addEventListener('change', () => { tr.querySelector('.source-id').value = ''; });
      tr.querySelector('.remove').addEventListener('click', () => { channels.splice(index, 1); renderRows(); });
      body.append(fragment);
    });
    $('count').textContent = `${channels.length} 個來源`;
  }
  function collectRows() {
    const rows = [...$('channel-rows').querySelectorAll('tr:not(.empty)')];
    const result = rows.map((tr) => {
      const kind = tr.querySelector('.kind').value;
      const id = extractId(tr.querySelector('.source-id').value, kind);
      const name = tr.querySelector('.source-name').value.trim();
      return kind === 'channel' ? { channel_id: id, ...(name ? { name } : {}) } : { playlist_id: id, ...(name ? { name } : {}) };
    });
    const seen = new Set();
    for (const item of result) {
      const id = item.channel_id || item.playlist_id;
      if (seen.has(id)) throw new Error(`來源重複：${id}`);
      seen.add(id);
    }
    return result;
  }
  async function loadConfig() {
    const { owner, repo, branch } = repoInfo();
    const url = `https://raw.githubusercontent.com/${encodeURIComponent(owner)}/${encodeURIComponent(repo)}/${encodeURIComponent(branch)}/data/config/channels.json`;
    const response = await fetch(url, { cache: 'no-store' });
    if (!response.ok) throw new Error(`讀取 channels.json 失敗（HTTP ${response.status}）。請確認檔案已存在且 Pages／Repository 公開可讀。`);
    const data = await response.json();
    if (!data || !Array.isArray(data.channels)) throw new Error('channels.json 格式錯誤：需要 channels 陣列。');
    channels = data.channels; renderRows();
  }
  async function dispatch(file, inputs) {
    const { owner, repo, branch } = repoInfo();
    await gh(`/repos/${owner}/${repo}/actions/workflows/${file}/dispatches`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ref: branch, inputs })
    });
  }
  function statusLabel(run) {
    if (run.status === 'queued' || run.status === 'waiting' || run.status === 'pending') return '排隊中';
    if (run.status === 'in_progress') return '執行中';
    if (run.status === 'completed') {
      return ({ success: '成功', failure: '失敗', cancelled: '已取消', skipped: '已略過', timed_out: '逾時', action_required: '需要處理' })[run.conclusion] || run.conclusion || '已完成';
    }
    return run.status || '未知';
  }
  async function loadWorkflowRuns(file, targetId, emptyText) {
    const { owner, repo } = repoInfo();
    const data = await gh(`/repos/${owner}/${repo}/actions/workflows/${file}/runs?per_page=6`);
    const box = $(targetId); box.replaceChildren();
    if (!data.workflow_runs?.length) {
      const p = document.createElement('p'); p.className = 'hint'; p.textContent = emptyText; box.append(p); return;
    }
    data.workflow_runs.forEach(run => {
      const item = document.createElement('div'); item.className = 'run';
      const left = document.createElement('div');
      const title = document.createElement('strong'); title.textContent = run.display_title || run.name || file;
      const small = document.createElement('small');
      const started = run.run_started_at || run.created_at;
      const duration = run.updated_at && started ? ` · 更新 ${new Date(run.updated_at).toLocaleString()}` : '';
      small.textContent = `${run.actor?.login || 'unknown'} · ${started ? new Date(started).toLocaleString() : '時間未知'}${duration}`;
      const link = document.createElement('a'); link.href = run.html_url; link.target = '_blank'; link.rel = 'noopener noreferrer'; link.textContent = '查看 GitHub 日誌'; link.className = 'run-link';
      left.append(title, small, link);
      const right = document.createElement('span'); right.className = 'pill';
      right.textContent = statusLabel(run);
      if (run.status === 'in_progress') right.classList.add('running');
      if (run.conclusion === 'failure' || run.conclusion === 'timed_out') right.classList.add('failed');
      if (run.conclusion === 'success') right.classList.add('succeeded');
      item.append(left, right); box.append(item);
    });
  }
  async function loadRuns() {
    await Promise.all([
      loadWorkflowRuns(pipelineWorkflow, 'pipeline-runs', '尚無抓歌流程執行紀錄。'),
      loadWorkflowRuns(workflow, 'runs', '尚無設定更新執行紀錄。'),
      loadWorkflowRuns(reviewWorkflow, 'review-runs', '尚無歌曲審核執行紀錄。')
    ]);
  }

  async function loadAliases() {
    const { owner, repo, branch } = repoInfo();
    const url = `https://raw.githubusercontent.com/${encodeURIComponent(owner)}/${encodeURIComponent(repo)}/${encodeURIComponent(branch)}/data/aliases/aliases.json`;
    const response = await fetch(url, { cache: 'no-store' });
    if (response.status === 404) { aliases = []; renderAliases(); return; }
    if (!response.ok) throw new Error(`讀取 Alias 失敗（HTTP ${response.status}）。`);
    const payload = await response.json();
    if (payload.schema_version !== 1 || !Array.isArray(payload.aliases)) throw new Error('aliases.json 格式錯誤。');
    aliases = payload.aliases; renderAliases();
  }
  function resetAliasForm() {
    $('alias-source').value = ''; $('alias-canonical').value = ''; $('alias-artist').value = '';
    $('alias-old-source').value = ''; $('save-alias').textContent = '新增 Alias';
    $('cancel-alias-edit').hidden = true;
  }
  function renderAliases() {
    const body = $('alias-rows'); if (!body) return;
    body.replaceChildren(); $('alias-count').textContent = `${aliases.length} 筆 Alias`;
    const query = ($('alias-search')?.value || '').trim().toLocaleLowerCase();
    const visible = aliases.filter(a => [a.source,a.canonical,a.artist,a.reviewed_from].some(v => String(v || '').toLocaleLowerCase().includes(query)));
    $('alias-count').textContent = query ? `${visible.length} / ${aliases.length} 筆 Alias` : `${aliases.length} 筆 Alias`;
    if (!visible.length) { const tr=document.createElement('tr');tr.className='empty';const td=document.createElement('td');td.colSpan=5;td.textContent=aliases.length?'沒有符合搜尋條件的 Alias。':(token?'目前沒有 Alias。人工審核核准或手動新增後會出現在這裡。':'請先解鎖 Repository。');tr.append(td);body.append(tr);return; }
    visible.forEach((alias) => {
      const tr=document.createElement('tr');
      for (const value of [alias.source,alias.canonical,alias.artist||'',alias.reviewed_from||'']) { const td=document.createElement('td');td.textContent=value;tr.append(td); }
      const actions=document.createElement('td');actions.className='alias-actions';
      const edit=document.createElement('button');edit.type='button';edit.className='secondary';edit.textContent='修改';edit.disabled=!token;
      edit.addEventListener('click',()=>{ $('alias-old-source').value=alias.source;$('alias-source').value=alias.source;$('alias-canonical').value=alias.canonical;$('alias-artist').value=alias.artist||'';$('save-alias').textContent='儲存修改';$('cancel-alias-edit').hidden=false;$('alias-source').focus(); });
      const del=document.createElement('button');del.type='button';del.className='danger';del.textContent='刪除';del.disabled=!token;
      del.addEventListener('click',async()=>{if(!confirm(`確定刪除 Alias「${alias.source}」？`))return;try{del.disabled=true;await dispatch(aliasWorkflow,{alias_action:'delete',source:alias.source,old_source:'',canonical:'',artist:''});notify('刪除 Alias 的工作已送出；成功後重新整理清單。');await loadRuns();}catch(e){notify(e.message,true);}finally{del.disabled=false;}});
      actions.append(edit,del);tr.append(actions);body.append(tr);
    });
  }
  $('save-alias').addEventListener('click',async()=>{
    const source=$('alias-source').value.trim(),canonical=$('alias-canonical').value.trim(),artist=$('alias-artist').value.trim(),old=$('alias-old-source').value.trim();
    if(!source||!canonical){notify('原始表記與正式歌名不可空白。',true);return;}
    const action=old?'update':'add';
    if(!confirm(action==='add'?'確定新增這筆 Alias？正式歌名必須存在於歌曲 CSV。':'確定更新這筆 Alias？'))return;
    try{$('save-alias').disabled=true;await dispatch(aliasWorkflow,{alias_action:action,source,old_source:old,canonical,artist});notify('Alias 更新工作已送出；請稍後重新整理確認結果。');await loadRuns();}
    catch(e){notify(e.message,true);}finally{$('save-alias').disabled=false;}
  });
  $('cancel-alias-edit').addEventListener('click',resetAliasForm);
  $('alias-search').addEventListener('input',renderAliases);
  $('refresh-aliases').addEventListener('click',async()=>{try{await loadAliases();notify('Alias 清單已更新。');}catch(e){notify(e.message,true);}});
  $('unlock').addEventListener('click', async () => {
    if (busy) return;
    try {
      const { owner, repo } = repoInfo();
      token = $('pat').value.trim(); if (!token) throw new Error('請輸入 Fine-grained PAT。');
      busy = true; $('unlock').disabled = true;
      await gh(`/repos/${owner}/${repo}`);
      await loadConfig(); await loadRuns(); await loadPending(); await loadAliases(); setUnlocked(true); notify('Repository 已連線，掃描來源、待審核資料與 Alias 已載入。');
    } catch (error) { token = ''; setUnlocked(false); notify(error.message, true); }
    finally { busy = false; $('unlock').disabled = false; }
  });
  $('lock').addEventListener('click', () => { token = ''; channels = []; pendingRecords = []; aliases = []; renderRows(); renderPending(); renderAliases(); resetAliasForm(); setUnlocked(false); $('runs').textContent = '已鎖定。'; $('pipeline-runs').textContent = '已鎖定。'; $('review-runs').textContent = '已鎖定。'; $('alias-runs').textContent = '已鎖定。'; notify('已清除頁面記憶體中的 Token。'); });
  $('add-channel').addEventListener('click', () => { channels.push({ _kind: 'channel', channel_id: '', name: '' }); renderRows(); const rows = $('channel-rows').querySelectorAll('tr'); rows[rows.length - 1]?.querySelector('.source-id')?.focus(); });
  $('save-channels').addEventListener('click', async () => {
    try {
      const clean = collectRows();
      if (!confirm(`確定將 ${clean.length} 個掃描來源送交 GitHub Actions 更新 channels.json？`)) return;
      $('save-channels').disabled = true;
      await dispatch(workflow, { admin_action: 'update_channels', channels_json: JSON.stringify({ channels: clean }) });
      channels = clean; renderRows(); notify('設定更新工作已送出。請稍後重新整理執行狀態，成功後設定才會寫入 Repository。');
      await loadRuns();
    } catch (error) { notify(error.message, true); }
    finally { $('save-channels').disabled = false; }
  });
  async function sha256Hex(value) {
    const bytes = new TextEncoder().encode(value);
    const digest = await crypto.subtle.digest('SHA-256', bytes);
    return [...new Uint8Array(digest)].map(x => x.toString(16).padStart(2, '0')).join('');
  }
  function unwrapPending(item) {
    return item && item.result && typeof item.result === 'object' ? item.result : item;
  }
  async function loadPending() {
    const { owner, repo, branch } = repoInfo();
    const url = `https://raw.githubusercontent.com/${encodeURIComponent(owner)}/${encodeURIComponent(repo)}/${encodeURIComponent(branch)}/data/pending/publish-pending.jsonl`;
    const response = await fetch(url, { cache: 'no-store' });
    if (response.status === 404) { pendingRecords = []; renderPending(); return; }
    if (!response.ok) throw new Error(`讀取待審核資料失敗（HTTP ${response.status}）。`);
    const body = await response.text();
    const lines = body.split(/\r?\n/).filter(line => line.trim());
    const seen = new Map(); pendingRecords = [];
    for (const line of lines) {
      let item;
      try { item = JSON.parse(line); } catch (_) { continue; }
      const occurrence = seen.get(line) || 0; seen.set(line, occurrence + 1);
      const id = await sha256Hex(`${line}\n#${occurrence}`);
      pendingRecords.push({ id, item, result: unwrapPending(item) });
    }
    renderPending();
  }
  function renderPending() {
    const box = $('pending-list'); if (!box) return;
    box.replaceChildren();
    $('pending-count').textContent = `${pendingRecords.length} 筆待審核`;
    if (!pendingRecords.length) {
      const empty = document.createElement('div'); empty.className = 'pending-empty';
      empty.textContent = token ? '目前沒有待審核歌曲。' : '請先解鎖 Repository。'; box.append(empty); return;
    }
    pendingRecords.forEach(record => {
      const item = record.result || {}; const row = item.row || {};
      const pending = item.pending || {}; const source = pending.source || {};
      const card = document.createElement('article'); card.className = 'pending-card';
      const heading = document.createElement('h3'); heading.textContent = row.title || source.song_name || source.content || '未命名／待判斷資料'; card.append(heading);
      const meta = document.createElement('div'); meta.className = 'pending-meta';
      const video = row.video || source.video || source.video_id || '';
      const bits = [row.date || source.date || source.published_jst || '', row.start || source.start || source.timestamp || '', row.stream_title || source.stream_title || source.video_title || '', item.reason || pending.reason || record.item.reason || '待人工確認'];
      bits.filter(Boolean).forEach(value => { const span = document.createElement('span'); span.textContent = String(value); meta.append(span); });
      if (video) { const link = document.createElement('a'); link.href = `https://www.youtube.com/watch?v=${encodeURIComponent(video)}`; link.target = '_blank'; link.rel = 'noopener noreferrer'; link.textContent = '開啟影片'; meta.append(link); }
      card.append(meta);
      const raw = document.createElement('div'); raw.className = 'pending-raw';
      raw.textContent = pending.raw_content || source.content || source.raw_content || '(沒有保留原始留言文字)'; card.append(raw);
      const fields = document.createElement('div'); fields.className = 'pending-fields';
      const titleLabel = document.createElement('label'); titleLabel.textContent = '確認歌名';
      const titleInput = document.createElement('input'); titleInput.className = 'review-title'; titleInput.value = row.title || source.standard_song || source.song_name || ''; titleInput.maxLength = 300; titleLabel.append(titleInput);
      const artistLabel = document.createElement('label'); artistLabel.textContent = '確認歌手（可留空）';
      const artistInput = document.createElement('input'); artistInput.className = 'review-artist'; artistInput.value = row.artist || source.standard_artist || source.artist_name || ''; artistInput.maxLength = 200; artistLabel.append(artistInput);
      fields.append(titleLabel, artistLabel); card.append(fields);
      const actions = document.createElement('div'); actions.className = 'pending-actions';
      const approve = document.createElement('button'); approve.className = 'primary'; approve.textContent = '確認並加入歌曲庫'; approve.disabled = !token;
      const aliasLabel = document.createElement('label'); aliasLabel.className = 'alias-choice'; const aliasCheck = document.createElement('input'); aliasCheck.type = 'checkbox'; aliasCheck.checked = true; aliasLabel.append(aliasCheck, document.createTextNode(' 將原始辨識歌名加入 Alias，供下次自動辨識')); card.append(aliasLabel);
      approve.addEventListener('click', () => submitReview(record.id, 'approve', titleInput.value, artistInput.value, approve, aliasCheck.checked));
      const reject = document.createElement('button'); reject.className = 'danger'; reject.textContent = '駁回'; reject.disabled = !token;
      reject.addEventListener('click', () => { if (confirm('確定駁回這筆資料？原始內容會保留在審核紀錄，不會加入歌曲 CSV。')) submitReview(record.id, 'reject', '', '', reject); });
      actions.append(approve, reject); card.append(actions); box.append(card);
    });
  }
  async function submitReview(id, decision, title, artist, button, addToAlias = false) {
    if (decision === 'approve' && !title.trim()) { notify('請先填寫確認後的歌名。', true); return; }
    try {
      button.disabled = true;
      await dispatch(reviewWorkflow, { review_id: id, decision, title: title.trim(), artist: artist.trim(), add_to_alias: addToAlias ? 'true' : 'false' });
      notify(decision === 'approve' ? '審核工作已送出；待 Actions 成功發布後，資料才會從待審核清單移除。' : '駁回工作已送出；請稍後重新整理確認。');
      await loadRuns();
    } catch (error) { notify(error.message, true); }
    finally { button.disabled = false; }
  }
  $('refresh-pending').addEventListener('click', async () => { try { await loadPending(); notify('已重新讀取待審核資料。'); } catch (error) { notify(error.message, true); } });
  $('refresh-runs').addEventListener('click', async () => { try { await loadRuns(); notify('已更新執行紀錄。'); } catch (error) { notify(error.message, true); } });
  $('run-pipeline').addEventListener('click', async () => {
    if (!confirm('確定手動啟動完整抓歌流程？')) return;
    try { $('run-pipeline').disabled = true; await dispatch(pipelineWorkflow, {}); notify('抓歌流程已送出。請到執行狀態或 GitHub Actions 查看結果。'); }
    catch (error) { notify(error.message, true); }
    finally { $('run-pipeline').disabled = false; }
  });
})();
