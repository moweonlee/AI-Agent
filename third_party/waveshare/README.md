# Waveshare 공식 UGV 코드

## 가져온 저장소

| 항목 | 값 |
| --- | --- |
| 저장소 | https://github.com/waveshareteam/ugv_rpi |
| 로컬 위치 | `third_party/waveshare/ugv_rpi` |
| 확보 일자 | 2026년 12월 4일 |
| 커밋 | `3ae9f203f61bfaaf123ee376f78247d007880b0c` |
| 내려받기 방식 | `git clone --depth 1`, 가져온 시점의 기본 브랜치 |
| 원본 변경 | 없음 |
| 라이선스 | 저장소의 GNU GPL version 3 원문 보존 |

[원본 LICENSE](ugv_rpi/LICENSE)와 [원본 README](ugv_rpi/README.md)를 함께 보존한다. 이 라이선스 표기는 해당 외부 코드에 대한 것이며, 프로젝트 전체의 라이선스를 새로 지정한 것은 아니다.

`ugv_rpi`는 상위 프로젝트의 Git 서브모듈로 등록되어 있다. 상위 커밋은 위 원본 커밋을 고정해 참조한다. 새 환경에서는 `git clone --recurse-submodules <저장소 주소>`로 받거나, 기존 체크아웃에서 `git submodule update --init --recursive`를 실행한다.

## 참고할 파일

| 경로 | 역할 |
| --- | --- |
| `base_ctrl.py` | `BaseController`, 좌우 속도 및 시리얼 JSON 명령 송신 |
| `config.yaml` | 공식 프로그램의 모델 및 기능 설정 |
| `cv_ctrl.py` | 공식 카메라 입력 및 영상 처리 예제 |
| `app.py` | 공식 웹 애플리케이션 |
| `requirements.txt` | 전체 데모 의존성 목록 |
| `setup.sh` | OS 설정과 패키지 설치를 포함한 설치 스크립트 |
| `autorun.sh` | 자동 실행 구성 |
| `AccessPopup/` | 네트워크 및 핫스폿 구성 관련 코드 |

## 관리 방식

원본 파일은 직접 수정하지 않고 자체 코드는 `src/jarvis_wheels`에 작성한다. 원본 업데이트는 하드웨어 호환성과 변경 내용을 검토한 뒤 수행하고, 적용 커밋을 이 문서에 갱신한다.

현재 원본 설치 및 자동 실행 스크립트는 실행하지 않았다. `setup.sh`는 UART, 부팅 설정, 시스템 서비스와 패키지를 변경하며, AccessPopup 설치는 네트워크 동작을 변경할 수 있다. 현재 SSH 연결 설정을 유지하려면 필요한 항목을 검토해 선택적으로 적용한다.
