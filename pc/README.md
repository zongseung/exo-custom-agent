# PC: Mistral 5 Nano

RTX 5060 Ti 16GB 두 장과 RAM 32GB가 있는 Windows PC에서 Mistral 5 Nano를 [Strata](https://github.com/Niko1221/Strata)로 실행하고, 맥북의 OpenCode에서 Tailscale로 접속한다. Mac mini의 EXO, 게이트웨이, 이미지 배포와는 아무것도 공유하지 않는다. WSL과 Docker는 쓰지 않는다.

```
맥북 OpenCode ── Tailscale + API 키 ──> PC의 Strata :8080
                                         ├ GPU 0  계산과 자주 쓰는 전문가
                                         ├ GPU 1  나머지 전문가의 일부를 고정 보관
                                         └ RAM    남은 전문가와 대화 캐시
```

아직 실제 PC에서 실행하지 않았다. 실행 옵션은 Strata 0.2.44의 코드로, OpenCode 설정은 2.6.7과 가짜 서버로 확인했다.

## PC 준비

1. NVIDIA 드라이버, [Git](https://git-scm.com/downloads/win), [Tailscale](https://tailscale.com/download)을 설치하고 Tailscale에 로그인한다. Tailscale 메뉴의 Preferences에서 Run unattended를 켜면 Windows에 로그인하기 전에도 연결된다.
2. PowerShell에서 Strata를 설치하고 새 창을 연다.
   ```powershell
   irm -TimeoutSec 120 https://github.com/Niko1221/Strata/releases/latest/download/install.ps1 | iex
   ```
3. 밖에서 쓰는 동안 PC가 잠들지 않게 한다.
   ```powershell
   powercfg /change standby-timeout-ac 0
   ```
4. 저장소를 받는다.
   ```powershell
   git clone https://github.com/zongseung/exo-custom-agent.git
   cd exo-custom-agent
   ```

## PC에서 실행

```powershell
powershell -ExecutionPolicy Bypass -File .\pc\start.ps1 -Single   # GPU 0 한 장. 비교용
powershell -ExecutionPolicy Bypass -File .\pc\start.ps1           # 두 장
strata launch --status
strata launch --stop
```

처음에는 엔진과 모델 38GB를 받는다. 모델을 NVMe의 다른 폴더에 두려면 뒤에 `--data-dir D:\strata`처럼 붙인다. HDD에는 두지 않는다. Windows가 네트워크 허용을 물으면 개인 네트워크를 허용한다. PC를 다시 시작하면 이 명령도 다시 실행한다.

두 장으로 켠 뒤 엔진 로그에 `PEER-POOL`이 있어야 두 장을 함께 쓰는 것이다.

```powershell
Select-String PEER-POOL $env:LOCALAPPDATA\Strata\launch\*.engine.log
```

쓰는 속도가 갑자기 떨어지면 GPU 메모리가 넘친 것일 수 있으므로 `--set vram-gib=13.5`를 붙여 다시 실행한다.

## 맥북에서 접속

PC에서 `strata launch --show-key`로 키를 확인하고, 맥북의 저장소에 `pc/.env`를 만든다. 이 파일은 git에 올라가지 않는다.

```sh
STRATA_URL=http://PC의-Tailscale-이름:8080/v1
STRATA_API_KEY=확인한-키
```

작업할 폴더에서 실행한다.

```sh
~/Nemotron-agent/pc/opencode.sh
```

| 에이전트 | 용도 | 생각 강도 |
|---|---|---|
| `mistral` | 코딩, 글쓰기, 일반 작업 | high |
| `mistral-math` | 수학. 파일은 읽기만 한다 | max |

이 명령으로 켠 OpenCode는 `~/.config/opencode` 대신 이 폴더의 [설정](opencode.json)만 읽는다. 평소에 쓰는 OpenCode는 그대로다. 파일 수정, 셸, 웹은 실행하기 전에 묻는다. 입력은 96K, 출력은 32K 토큰까지이고 긴 대화는 Mistral이 직접 요약한다.

## 검사

```sh
python3 pc/check.py              # 전체. 수학이 가장 오래 걸린다
python3 pc/check.py speed        # speed, tools, korean, math 중 골라서
```

한 장과 두 장에서 각각 `speed`를 실행해 비교한다. 답변 전체는 `pc/check.log`에 쌓인다.

| 항목 | 기준 |
|---|---|
| 읽기 | 두 장이 한 장보다 느리지 않음 |
| 쓰기 | 초당 40토큰 이상 |
| 도구 호출 | 20번 모두 성공 |
| 한국어 | 외국 글자와 빈 답 없음 |
| 수학 | 10문제에서 high와 max 비교 |
| PC의 남은 RAM | 4GB 이상. 작업 관리자에서 확인 |

두 장에서 읽기만 느리면 GPU 1의 연결 폭을 확인한다. 이 PC의 메인보드(Gigabyte Z790 UD)는 맨 아래 슬롯이 x4이므로 `1, 4`가 나와야 한다.

```powershell
nvidia-smi --query-gpu=index,pcie.link.width.current --format=csv
```

## 업데이트

맥북에서 고쳐 푸시한 뒤 PC에서 받는다. Strata는 따로 업데이트한다.

```powershell
git pull
strata update
powershell -ExecutionPolicy Bypass -File .\pc\start.ps1
```
