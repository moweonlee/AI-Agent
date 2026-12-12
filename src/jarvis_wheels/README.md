# 자체 로봇 소프트웨어

향후 Jarvis-Wheels의 사용자 추적, 주행 판단, 에이전트와 정보 출력 코드를 작성할 위치다.

`vision` 모듈에 V4L2 USB 카메라와 CSRT를 사용하는 사용자 지정 대상 추적 프로그램이 있다. 실행 방법은 `docs/VISION_TRACKING.md`를 참고한다. 아직 모터 제어와는 연결하지 않았다. 외부 Waveshare 코드는 `third_party/waveshare/ugv_rpi`에 원본으로 유지한다.

초기 개발은 하드웨어 연결과 정지 가능한 수동 주행부터 시작하며, 사용자 추종과 LiDAR 통합은 그 위에 추가한다.
