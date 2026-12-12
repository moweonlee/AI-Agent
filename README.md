# Jarvis-Wheels 이동형 로봇 에이전트

Raspberry Pi 5와 Waveshare UGV02를 이용해 사용자를 따라다니며 도움을 제공하는 로봇 프로젝트다. 사용자 추적, 이동 판단, 주행 제어, 정보 출력을 분리해 개발하고, 이후 LiDAR와 프로젝터를 확장한다.

## 현재 준비 상태

- Raspberry Pi 5의 OS, Wi-Fi, SSH 연결을 확인했다.
- Waveshare UGV02와 360° 2축 시리얼 버스 서보 팬틸트 모듈을 확보했다. 팬틸트의 정확한 구성과 단독 구동은 확인 예정이다.
- Waveshare 공식 `ugv_rpi` 저장소를 로컬에 가져왔다.
- 공식 주행 제어 코드의 위치와 의존성을 정리했다.
- 사용자 정의 코드와 설정을 둘 폴더를 준비했다.
- V4L2 USB 카메라와 OpenCV CSRT를 이용한 카메라 추적 실험 프로그램을 추가했다.
- Raspberry Pi에 카메라 실험 프로그램과 OS 제공 의존성을 설치하고, Logitech C250의 실제 영상 입력 및 웹 API를 확인했다.
- 자체 주행 코드와 모터 동작 시험은 아직 수행하지 않았다.

## 카메라 추적 실험

Pi에서 프로그램 실행 중에는 PC 브라우저로 **http://172.30.1.210:8080**에 접속한다. 초점 확인 영역의 확대 영상과 선명도를 보고 렌즈를 직접 조절한 뒤, ‘추적 대상 선택’ 모드에서 사람을 드래그해 지정한다. 모터는 제어하지 않는다. 현재 배포는 임시 실행으로 재부팅 시 자동으로 시작하지 않는다.

실행, 사용 방법과 확인된 한계는 [영상 추적 안내](docs/VISION_TRACKING.md)에 정리했다.

## 폴더 구성

```text
ai-agent/
├── README.md
├── PROJECT_OVERVIEW.md           # 목표, 요구사항, 개발 단계
├── project_build_log.md          # 기존 부품 구매 기록
├── requirements.txt             # 기존 의존성
├── requirements-hardware.txt    # 공식 주행 제어 모듈의 직접 의존성
├── docs/
│   └── HARDWARE_CONTROL.md      # 제어 구조와 연결 전 확인 사항
├── config/
│   └── README.md                # 향후 프로젝트 설정 위치
├── src/
│   └── jarvis_wheels/
│       └── README.md            # 향후 자체 개발 코드 위치
├── third_party/
│   └── waveshare/
│       ├── README.md            # 출처, 고정한 커밋, 원본 관리 방식
│       └── ugv_rpi/             # 공식 저장소의 Git 서브모듈
└── downloads/                   # 기존 OS 이미지와 진단 자료
```

## 공식 주행 제어 코드

핵심 파일은 [base_ctrl.py](third_party/waveshare/ugv_rpi/base_ctrl.py)이며, 함께 사용하는 [config.yaml](third_party/waveshare/ugv_rpi/config.yaml)도 원본 위치에 보존했다.

`BaseController.base_speed_ctrl(left, right)`는 좌우 속도를 JSON 명령으로 만들어 ESP32 제어기에 전송한다. Raspberry Pi가 모터를 직접 구동하는 구조가 아니라, ESP32에 주행 명령을 보내는 구조다. 실제 배선과 장치 설정은 [하드웨어 제어 안내](docs/HARDWARE_CONTROL.md)를 따른다.

지금은 코드 확보와 프로젝트 구조 준비 단계다. 공식 저장소의 전체 데모에는 웹 UI, 카메라, 오디오 등도 포함돼 있지만, 향후 자체 구현은 필요한 제어 기능부터 연결한다.

## 관련 문서

- [확보 하드웨어 상세 사양](docs/HARDWARE_SPECS.md)
- [하드웨어 구성·목표 사양·개발 계획](docs/DEVELOPMENT_PLAN.md)
- [USB 카메라 사용자 추적 실험과 실행 방법](docs/VISION_TRACKING.md)
- [프로젝트 기획과 개발 방향](PROJECT_OVERVIEW.md)
- [부품 구매 및 빌드 로그](project_build_log.md)
- [하드웨어 제어 안내](docs/HARDWARE_CONTROL.md)
- [가져온 공식 코드의 출처와 버전](third_party/waveshare/README.md)

## 현재 접속 정보

- Wi-Fi 고정 IP: `172.30.1.210`
- SSH 사용자: `agent`
- 접속 명령: `ssh agent@172.30.1.210`
- 유선 연결: DHCP를 사용하는 보조 연결

인증 정보는 코드나 저장소 문서에 추가하지 않는다.
