# UGV02 주행 제어 준비

## 제어 구조

```text
향후 사용자 명령과 카메라 추적
              ↓
       자체 주행 판단과 정지 처리
              ↓
  Waveshare BaseController Python 코드
              ↓ GPIO UART 시리얼 JSON
       UGV02의 ESP32 제어 보드
              ↓
           좌우 모터
```

공식 Raspberry Pi 프로그램은 [ugv_rpi](../third_party/waveshare/ugv_rpi/)에 있다. ESP32에서 실행되는 펌웨어는 별도 프로젝트이며, 현재 하위 제어기 펌웨어를 변경하거나 다시 굽지는 않았다.

## 확보한 제어 인터페이스

클래스는 `base_ctrl.BaseController`이며, 생성 시 실제 시리얼 포트와 통신 속도를 전달한다. 클래스 생성 즉시 시리얼 포트를 열고 명령 송신 스레드를 시작한다.

| 항목 | 내용 |
| --- | --- |
| 주행 메서드 | `base_speed_ctrl(input_left, input_right)` |
| 송신 형식 | `{"T":1,"L":left,"R":right}` 뒤에 줄바꿈 추가 |
| `L`, `R` | 왼쪽과 오른쪽 바퀴 속도 |
| UGV02 속도 단위 | m/s, 실제 제어기 모델 및 펌웨어 설정 확인 필요 |
| 일반 JSON 송신 | `base_json_ctrl(input_json)` |
| 정지 속도 명령 | 좌우 속도를 모두 `0`으로 지정 |
| 참고 통신 속도 | 공식 Raspberry Pi 5 예제는 `115200` 사용 |
| 참고 포트 | 공식 Raspberry Pi 5 예제는 `/dev/ttyAMA0` 사용, 실제 연결에서 확인 필요 |

좌우 속도가 같은 양수이면 전진, 같은 음수이면 후진하고, 좌우 속도 차이로 회전한다. 일반 바퀴형 UGV02는 옆으로 평행 이동하는 구조가 아니다.

공식 Python 클래스가 있다는 사실만으로 통신 단절 시 정지나 명령 유효 시간 처리가 검증된 것은 아니다. 실제 펌웨어 동작을 확인하고, 자체 주행 계층을 구현할 때 정지와 명령 만료 처리를 포함한다.

## 코드와 설정의 관계

`base_ctrl.py`는 같은 디렉터리의 `config.yaml`을 읽는다. 파일 하나만 다른 폴더에 복사하기보다 원본 디렉터리를 유지하고, 추후 자체 연결 모듈에서 참조한다.

공식 코드의 직접 외부 의존성은 `pyserial`, `PyYAML`, `numpy`다. 이를 준비할 때 사용할 목록은 [requirements-hardware.txt](../requirements-hardware.txt)에 분리했다. 전체 웹·카메라 데모용 `requirements.txt`와는 별개다. 이번 작업에서는 패키지를 설치하지 않았다.

## 실제 연결 전 확인 사항

1. UGV02에 설치된 ESP32 보드와 펌웨어의 모델 설정을 확인한다.
2. 공식 배선도에 따라 Raspberry Pi와 제어기를 연결하고, GND와 UART TX/RX 연결을 확인한다.
3. 실제 시리얼 장치 경로와 통신 속도를 확인한다. Linux 시리얼 콘솔과 로봇 제어가 같은 포트를 점유하지 않게 한다.
4. 다른 데모나 서비스가 같은 포트로 주행 명령을 보내지 않는지 확인한다.
5. 정지 상태와 상태 조회부터 확인한 뒤, 바퀴를 지면에서 띄우고 저속으로 방향과 정지를 시험한다.

UART 또는 USB 연결 방식은 실제 보드 구성에 맞춰 정한다. 위 `/dev/ttyAMA0`는 현재 장치에서 시험한 확정값이 아니다.

## 이후 개발 범위

- 수동 전진, 후진, 회전, 정지 인터페이스
- 최대 속도 제한과 명령 갱신 중단 시 정지
- 카메라 추적 결과를 주행 명령으로 변환하는 계층
- 향후 LiDAR의 장애물 정보를 받아 감속 및 우회 판단
- 상태, 오류, 정지 이유의 기록

현재는 이 기능들의 자체 코드를 구현하지 않았다.

## 공식 자료

- [UGV02 하드웨어와 JSON 명령](https://www.waveshare.com/wiki/UGV02)
- [Raspberry Pi 상위 제어 프로그램](https://github.com/waveshareteam/ugv_rpi)
- [ESP32 일반 제어 펌웨어](https://github.com/waveshareteam/ugv_base_general)
- [ESP32 ROS 계열 제어 펌웨어](https://github.com/waveshareteam/ugv_base_ros)
