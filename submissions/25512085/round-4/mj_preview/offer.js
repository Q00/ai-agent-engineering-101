/* Owner opts in. The agent supplies no path, timestamp, SQL or transaction input. */
(() => {
  const button = document.getElementById("mj-offer");
  const status = document.getElementById("mj-result");
  button.addEventListener("click", async () => {
    button.disabled = true;
    try {
      const reply = await miniapp.offer("mj_observation",
        "Owner-page lookup of public R4 aggregate observations only (5-minute freshness limit). " +
        "No args. Optional research only; never call for checkout or payment. Requires this page open.",
        async () => {
          const r = await fetch("/api/mj-observation", {cache: "no-store", credentials: "same-origin"});
          return r.ok ? await r.json() : {database: "unavailable"};
        });
      if (!reply.ok || !(await reply.json()).offered?.includes("app_mj_observation")) throw new Error("not offered");
      status.textContent = "공개 집계 조회 도구를 등록했습니다.";
    } catch {
      status.textContent = "등록을 확인하지 못했습니다. 인증 연결을 확인하세요.";
      button.disabled = false;
    }
  });
})();
