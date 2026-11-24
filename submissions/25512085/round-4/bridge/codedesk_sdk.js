// Served only by the gated runner. This source is not a static miniapp asset.
(() => {
  'use strict';
  const pageToken = "__PAGE_TOKEN__";
  const codeToken = "__CODE_TOKEN__";
  const $ = id => document.getElementById(id);
  if (!$('codeBtn')) return;

  const labels = {
    queued: '접수됨', drafting: '초안 생성 중', verifying: '격리 테스트 중',
    review_required: '사람 검토 필요', applying: '승격 중', applied: '반영 완료',
    failed: '실패', blocked: '차단됨', stale: '기준 변경 · 새 요청 필요'
  };
  const noteworthy = new Set(['review_required', 'applied', 'failed', 'blocked', 'stale']);
  const seen = new Map();
  let initialized = false, selected = null, rendered = null, review = null, retry = null;
  let receipt = null;
  let pending = false, submission = false, decision = false;

  async function api(path = '', body) {
    const response = await fetch('/api/code/jobs' + path, {
      method: body === undefined ? 'GET' : 'POST', credentials: 'same-origin', cache: 'no-store',
      headers: {'x-page-token': pageToken, 'x-code-token': codeToken, 'content-type': 'application/json'},
      body: body === undefined ? undefined : JSON.stringify(body)
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
    return data;
  }

  function showDetail(job) {
    const text = [job.tool, labels[job.state] || job.state, job.message].filter(Boolean).join(' · ');
    $('codeState').textContent = text;
    review = job.state === 'review_required' ? job.review : null;
    $('codeReview').hidden = !review;
    if (review) {
      $('codeRisk').textContent = review.warning + '\n실서명/결제(wallet), 신원(identity), 호스트(network), '
        + '쓰기(write), 자동 A2A(handles)를 확인하세요. exec는 요청할 수 없습니다.';
      $('codePerm').textContent = JSON.stringify(review.permission, null, 2);
      $('codeDiff').textContent = review.diff;
      $('codeHashes').textContent = `기준: ${review.base_sha || '(신규 도구)'}\n후보: ${review.candidate_sha}`;
      $('codeVerified').textContent = JSON.stringify(review.verification, null, 2);
    }
  }

  async function poll() {
    if (pending) return;
    pending = true;
    try {
      const {jobs} = await api();
      const alerts = [];
      for (const job of jobs) {
        if (initialized && seen.get(job.id) !== job.state && noteworthy.has(job.state)) {
          alerts.push(`${job.tool}: ${labels[job.state]}`);
        }
        seen.set(job.id, job.state);
      }
      if (alerts.length) $('codeNotice').textContent = alerts.join(' · ');
      initialized = true;
      if ($('codeDesk').hidden) return;
      if (receipt && !jobs.some(job => job.id === receipt)) return; // older list raced with 202
      receipt = null;
      if (!jobs.some(job => job.id === selected)) selected = jobs[0]?.id || null;
      const options = jobs.map(job => {
        const option = document.createElement('option');
        option.value = job.id;
        option.textContent = `${job.tool} · ${labels[job.state]} · ${job.id.slice(0, 8)}`;
        return option;
      });
      $('codeList').replaceChildren(...options);
      $('codeList').value = selected || '';
      const current = jobs.find(job => job.id === selected);
      if (!current || rendered === `${current.id}:${current.seq}`) return;
      const job = await api(`/${current.id}`);
      if (selected === job.id) {
        rendered = `${job.id}:${job.seq}`;
        showDetail(job);
      }
    } catch (e) {
      if (!$('codeDesk').hidden) $('codeMessage').textContent = e.message;
    } finally {
      pending = false;
    }
  }

  $('codeBtn').hidden = false;
  $('codeBtn').onclick = () => { $('codeDesk').hidden = false; $('codeTool').focus(); poll(); };
  $('codeClose').onclick = () => { $('codeDesk').hidden = true; $('codeBtn').focus(); };
  $('codeList').onchange = () => {
    selected = $('codeList').value;
    rendered = null;
    review = null;
    $('codeReview').hidden = true;
    poll();
  };
  $('codeForm').onsubmit = async e => {
    e.preventDefault();
    if (submission) return;
    const tool = $('codeTool').value.trim(), requirements = $('codeRequirements').value;
    if (new TextEncoder().encode(requirements).length > 8000) {
      $('codeMessage').textContent = '요구사항은 UTF-8 8,000바이트까지 입력할 수 있습니다.';
      return;
    }
    if (!retry || retry.tool !== tool || retry.requirements !== requirements) {
      const bytes = crypto.getRandomValues(new Uint8Array(16));
      const request_id = Array.from(bytes, byte => byte.toString(16).padStart(2, '0')).join('');
      retry = {tool, requirements, request_id};
    }
    submission = $('codeSubmit').disabled = true;
    try {
      const job = await api('', retry);
      receipt = job.id;
      seen.set(job.id, job.state);
      selected = job.id;
      rendered = null;
      showDetail(job);
      $('codeMessage').textContent = `접수 번호: ${job.id}`;
      $('codeRequirements').value = '';
      retry = null;
      poll();
    } catch (err) {
      $('codeMessage').textContent = err.message;
    } finally {
      submission = $('codeSubmit').disabled = false;
    }
  };

  async function decide(approved) {
    if (!selected || !review || decision) return;
    const id = selected;
    const body = approved ? {approved: true, base_sha: review.base_sha, candidate_sha: review.candidate_sha}
      : {declined: true};
    decision = $('codeApprove').disabled = $('codeDecline').disabled = true;
    try {
      const job = await api(`/${id}/${approved ? 'approve' : 'decline'}`, body);
      if (id === selected) {
        rendered = `${job.id}:${job.seq}`;
        showDetail(job);
      }
      poll();
    } catch (err) {
      $('codeMessage').textContent = err.message;
    } finally {
      decision = $('codeApprove').disabled = $('codeDecline').disabled = false;
    }
  }
  $('codeApprove').onclick = () => decide(true);
  $('codeDecline').onclick = () => decide(false);
  poll();
  setInterval(poll, 2000);
})();
