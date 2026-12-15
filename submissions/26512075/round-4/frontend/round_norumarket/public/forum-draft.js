(() => {
  const panel = document.getElementById('sale-draft');
  const preview = document.getElementById('sale-preview');
  const button = document.getElementById('sale-publish');
  const feedback = document.getElementById('sale-result');
  let posting = false;
  miniapp.onState(({forum_draft: draft, forum_activity: activity = []}) => {
    const history = document.getElementById('sale-activity');
    const labels = {posted: '게시 완료', duplicate: '새 중복 글 확인', unverified: '최근 게시 시각 확인 보류',
      unavailable: '포럼 조회 지연', stock_unavailable: '재고 조회 지연', insufficient_stock: '판매 수량 부족',
      uncertain: '게시 결과 확인 필요', rejected: '시장 게시 거절', awaiting_operator: '승인 대기'};
    history.textContent = activity.filter(row => row.state !== 'awaiting_operator').map(row => {
      const status = row.state === 'cooldown'
        ? new Date(row.retry_at * 1000).toLocaleTimeString('ko-KR') + '부터 재게시 가능'
        : labels[row.state] || '게시 결과 확인 필요';
      return row.sku + ' · ' + status + (row.post ? ' · #' + row.post : '') + '\n' + row.text;
    }).join('\n\n');
    if (!history.textContent && !draft) history.textContent = '판매 포럼 · 다음 상품 확인 대기 중';
    history.hidden = !history.textContent;
    panel.hidden = !draft;
    if (!draft) return;
    preview.textContent = draft.text;
    button.dataset.id = draft.request_id;
    button.disabled = posting;
  });
  button.addEventListener('click', async () => {
    if (posting || panel.hidden) return;
    posting = button.disabled = true;
    feedback.textContent = '게시 결과 확인 중…';
    try {
      const result = await miniapp.publishForumDraft(button.dataset.id);
      const messages = {
        posted: `게시글 #${result.post} 게시 확인`,
        duplicate: `기존 게시글 #${result.post}이 있어 게시를 멈췄습니다.`,
        cooldown: `기존 게시글 #${result.post} 등록 후 10분이 지나면 다시 게시할 수 있습니다.`,
        unverified: '기존 게시글의 등록 시각을 확인할 수 없습니다.',
        insufficient_stock: '판매 가능한 재고가 부족합니다.',
        stock_unavailable: '현재 재고를 확인할 수 없습니다. 잠시 후 다시 시도해 주세요.',
        stale: '초안이 만료되었거나 이미 처리되었습니다. 게시 결과는 대화에서 확인해 주세요.',
        uncertain: '게시 여부를 확인 중입니다. 포럼에서 기존 글을 확인해 주세요.',
        rejected: '시장이 게시 요청을 거절했습니다.',
      };
      feedback.textContent = messages[result.state] || '처리 결과를 확인할 수 없습니다. 대화와 포럼에서 확인해 주세요.';
    } catch {
      feedback.textContent = '연결이 끊겼습니다. 대화와 포럼에서 게시 결과를 확인해 주세요.';
    } finally {
      posting = false;
    }
  });
})();
