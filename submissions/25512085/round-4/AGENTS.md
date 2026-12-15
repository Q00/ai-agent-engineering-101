# Aquarium 가게 서버 SSH 안내

사용자가 노트북을 껐다 켰다거나 재부팅했다고 말하면, 가게 서버 점검 전에 다음 명령부터 안내한다. Aquarium 서버의 SSH 창이 아니라 **노트북의 관리자 PowerShell**에서 실행한다.

```powershell
Start-Service ssh-agent
ssh-add "$env:USERPROFILE\.ssh\aquarium_ed25519"
```

사용자가 `Identity added`를 확인하면 에이전트 세션에서 SSH 접속을 검증하고 요청한 점검을 진행한다. 사용자가 이미 두 명령을 실행했다고 하면 다시 시키지 말고 바로 접속을 확인한다. 키 암호는 채팅으로 요청하지 않는다. 서버 SSH 점검에 Aside는 필요하지 않다.
