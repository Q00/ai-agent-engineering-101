(() => {
  const placement = document.querySelector('[aria-labelledby="objective-title"]');
  if (!placement) return;
  const panel = document.createElement("section");
  panel.className = "status-panel";
  panel.id = "phone-alerts";
  panel.innerHTML = '<h2>아이폰 알림</h2><p role="status" class="empty"></p>'
    + '<button type="button" class="secondary" disabled>알림 켜기</button> '
    + '<button type="button" class="secondary" disabled>테스트 알림 보내기</button>';
  placement.after(panel);
  const status = panel.querySelector('[role="status"]');
  const [enable, test] = panel.querySelectorAll("button");
  const standalone = matchMedia("(display-mode: standalone)").matches || navigator.standalone;

  if (!standalone || !("serviceWorker" in navigator) || !("PushManager" in window)) {
    status.textContent = "아이폰에서 이 앱을 홈 화면에 추가하고, 홈 화면의 아이콘에서 열어 주세요.";
    return;
  }

  async function json(url, options) {
    const response = await fetch(url, options);
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "상점 연결을 다시 확인하세요.");
    return result;
  }

  function post(action, payload) {
    return json("/mobile/" + action, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(payload)
    });
  }

  function publicKey(value) {
    const base64 = value.replace(/-/g, "+").replace(/_/g, "/");
    return Uint8Array.from(atob(base64), byte => byte.charCodeAt(0));
  }

  async function setup() {
    const config = await json("/mobile/status");
    await navigator.serviceWorker.register("/mobile-sw.js", {scope: "/"});
    const registration = await navigator.serviceWorker.ready;
    const existing = await registration.pushManager.getSubscription();
    test.disabled = !existing || !config.subscribed || Notification.permission !== "granted";
    status.textContent = test.disabled
      ? "알림 켜기를 눌러 정산과 운영 현황을 받아보세요."
      : "테스트 알림 버튼으로 이 아이폰에서 수신을 확인할 수 있습니다.";
    enable.disabled = false;

    enable.addEventListener("click", async () => {
      // Safari requires the permission prompt to originate in the tap handler.
      try {
        const permission = await Notification.requestPermission();
        if (permission !== "granted") {
          status.textContent = "아이폰 설정에서 이 홈 화면 앱의 알림을 허용해 주세요.";
          return;
        }
        const subscription = await registration.pushManager.getSubscription()
          || await registration.pushManager.subscribe({
            userVisibleOnly: true,
            applicationServerKey: publicKey(config.publicKey)
          });
        await post("subscribe", subscription.toJSON());
        status.textContent = "알림이 연결되었습니다. 테스트 알림을 보내 수신을 확인하세요.";
        test.disabled = false;
      } catch (error) {
        status.textContent = error.message || "알림 연결에 실패했습니다.";
      }
    });

    test.addEventListener("click", async () => {
      test.disabled = true;
      try {
        await post("test", {});
        status.textContent = "테스트 알림을 보냈습니다. 아이폰 알림 센터를 확인하세요.";
      } catch (error) {
        status.textContent = error.message || "테스트 알림을 보내지 못했습니다.";
      } finally {
        test.disabled = false;
      }
    });
  }

  setup().catch(() => { status.textContent = "알림 연결 정보를 불러오지 못했습니다. 앱을 다시 열어 주세요."; });
})();
