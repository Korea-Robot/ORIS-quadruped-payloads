# Changelog

이 디렉터리(`ros2_interfaces/`)의 변경 이력입니다. 저장소의 다른 디렉터리 이력은 git log를 참조하십시오.

## [0.1.0] - 2026-11-30

2026년(3차년도) 공개 — 최초 릴리스

### 추가
- `oris_payload_sdk` ROS2 패키지 (ament_python, ROS2 Humble 기준)
  - GNSS/INS 데이터 취득 인터페이스 9종 구독 래퍼 및 데이터 유효성 검사 (`GnssMonitor`)
  - 자율주행·임무장비 서비스 기능 6종 호출 래퍼 (`MissionServices`): 기본 dry-run, 물리 동작 기능의 운영자 승인 정책, 요청 수락과 물리 동작 완료 구분
  - 엔드포인트 존재·타입 점검 (`check_endpoints`), 네임스페이스/timeout/QoS 외부 설정 (`SdkConfig`)
  - 다기종 공통 인터페이스 논리 모델, 명령 검증기, 어댑터 추상 클래스, mock 어댑터 (`common_interface`)
  - 명령행 도구 `oris_sdk` (`list`, `check`, `gnss`, `call`)
  - mock 로봇 노드 및 예제 3종 (GNSS 모니터, 서비스 호출, 공통 인터페이스)
  - 단위·통합(mock) 시험, flake8/pep257 시험
- 문서: README(설치·사용), API Reference, 공통 인터페이스 명세
