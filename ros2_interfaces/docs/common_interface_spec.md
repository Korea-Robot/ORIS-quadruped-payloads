# 다기종 다족형 로봇 공통 인터페이스 명세

명세 버전 1.0 · SDK 모듈 `oris_payload_sdk.common_interface`

서로 다른 다족형 로봇 플랫폼을 자율주행·임무 응용에서 동일한 상위 인터페이스로 다루기 위한 **논리 인터페이스 명세**입니다. 플랫폼별 SDK와의 연결은 각 플랫폼의 어댑터(`PlatformAdapter` 구현)가 담당합니다.

> 이 문서와 SDK 모듈은 설계 명세, 참조용 요청 검증기, 어댑터 추상 클래스, 시뮬레이션용 mock만 제공합니다. 특정 로봇의 제어·보행·위치추정·경로계획 구현은 포함하지 않습니다. "권장 ROS2 타입"은 표준 타입으로의 권장 매핑이며, 해당 엔드포인트가 구현되어 있다는 의미가 아닙니다.

## 1. 논리 인터페이스

| ID | 논리 API | 방향·형태 | 입력 / 출력 및 기능 | 권장 ROS2 타입 |
| --- | --- | --- | --- | --- |
| IF-01 | `get_capabilities` | 조회 / 응답 | `robot_id` → 지원 이동 축, 센서 유형, 모드, 속도 한계, 명세 버전 | 서비스 (정의 예정) |
| IF-02 | `robot_state` | 로봇 → 상위 / 발행 | `stamp`, `mode`, `ready`, `fault`, `battery`, `motion_state`. 운용 가능 상태 확인 | 메시지 (정의 예정) |
| IF-03 | `odometry` | 로봇 → 상위 / 발행 | `pose`, `twist`, `covariance`, `frame_id`. 국부 위치 및 속도 | `nav_msgs/msg/Odometry` |
| IF-04 | `imu` | 센서 → 상위 / 발행 | `orientation`, `angular_velocity`, `linear_acceleration`, 유효성 | `sensor_msgs/msg/Imu` |
| IF-05 | `point_cloud` | 센서 → 상위 / 발행 | `stamp`, `frame_id`, XYZ 및 선택적 intensity | `sensor_msgs/msg/PointCloud2` |
| IF-06 | `velocity_command` | 상위 → 로봇 / 명령 | `vx`, `vy`, `wz`, `stamp`, `sequence`, `valid_for`. 플랫폼 지원 축에 한해 이동 요청 | `geometry_msgs/msg/TwistStamped` + `sequence`, `valid_for` |
| IF-07 | `stop` | 상위 → 로봇 / 요청·응답 | `request_id`, `reason` → `accepted`, `error_code` | 서비스 (정의 예정) |
| IF-08 | `set_mode` | 상위 → 로봇 / 요청·응답 | `request_id`, `target_mode` → `accepted`, `current_mode`, `error_code` | 서비스 (정의 예정) |
| IF-09 | `navigate_to_pose` | 응용 → 자율주행 / 목표 | `goal_id`, `target_pose`, `frame_id` → 진행 상태, 결과, 취소 | `nav2_msgs/action/NavigateToPose` |
| IF-10 | `localization` | 추정 → 상위 / 발행 | map 기준 `pose`, `covariance`, `tracking_state` | `geometry_msgs/msg/PoseWithCovarianceStamped` |

GNSS/INS 데이터(외부 센서)는 [API Reference §2](api_reference.md#2-gnssins-토픽-9종)의 토픽 9종으로 제공되며 IF-04/IF-10의 입력으로 활용할 수 있습니다.

## 2. 명령 필드

| 필드 | 형식 / 단위 | 설명 |
| --- | --- | --- |
| `robot_id` | string | 대상 로봇 식별자 |
| `stamp` | time | 명령 생성 시각 |
| `sequence` | uint64 | 명령 순번; 중복·역순 검출 |
| `vx`, `vy` | float64 / m/s | 본체 기준 전방·횡방향 속도 |
| `wz` | float64 / rad/s | 본체 기준 요 회전 속도 |
| `valid_for` | duration / s | 명령 유효 시간; 만료 명령 거부 |

좌표 규약: 본체 x 전방, y 좌측, z 상방(REP-103), 반시계 방향 회전이 양(+)의 `wz`.

## 3. 상태 및 오류 코드

| 상태 / 코드 | 의미 및 처리 |
| --- | --- |
| `NOT_READY` / `READY` | 초기화 중 / 명령 수신 가능 |
| `MOVING` / `STOPPED` | 이동 중 / 정지 확인 |
| `FAULT` | 오류 감지; 신규 이동 명령 제한 |
| `OK` / `UNSUPPORTED` | 수락 / 지원하지 않는 기능 |
| `INVALID_ARGUMENT` / `STALE` | 범위 또는 형식 오류 / 만료 또는 역순 명령 |
| `NOT_READY` / `INTERNAL_ERROR` | 운용 불가 / 내부 처리 실패 |

## 4. 속도 명령 검증 규칙 (`CommandGate`)

어댑터는 IF-06 명령을 플랫폼 SDK에 전달하기 전에 아래 순서로 검사합니다. 하나라도 실패하면 전달하지 않습니다.

| 순서 | 조건 | 결과 |
| --- | --- | --- |
| 1 | 로봇 `FAULT` | `NOT_READY` |
| 2 | 로봇 `NOT_READY` 또는 `ready = false` | `NOT_READY` |
| 3 | 필드가 유한하지 않음, `sequence < 0`, `valid_for ≤ 0` | `INVALID_ARGUMENT` |
| 4 | 미지원 축에 0이 아닌 값 (모든 축을 한계 검사보다 먼저 확인) | `UNSUPPORTED` |
| 5 | 축별 한계 초과 | `INVALID_ARGUMENT` |
| 6 | `stamp`가 현재보다 미래(허용 0.1 s 초과) | `INVALID_ARGUMENT` |
| 7 | `now − stamp > valid_for` | `STALE` |
| 8 | `sequence ≤ 마지막 수락 sequence` | `STALE` |
| - | 모두 통과 | `OK`, sequence 갱신 |

플랫폼은 마지막으로 수락한 명령이 만료되면 스스로 정지해야 합니다(통신 단절 대비, TC-05).

## 5. 어댑터 구현 가이드

```python
from oris_payload_sdk.common_interface import (
    Capabilities, CommandGate, CommandResponse, PlatformAdapter, RobotState)

class MyRobotAdapter(PlatformAdapter):
    def __init__(self, robot_sdk):
        self._sdk = robot_sdk                     # 플랫폼 제조사 SDK
        self._gate = CommandGate(self.get_capabilities())

    def get_capabilities(self) -> Capabilities: ...
    def get_state(self, now_s) -> RobotState: ...
    def send_velocity(self, cmd, now_s) -> CommandResponse:
        r = self._gate.check(cmd, now_s, self.get_state(now_s))
        if r.accepted:
            ...                                   # 플랫폼 SDK 호출 (어댑터 구현자 작성)
        return r
    def stop(self, request_id, reason, now_s) -> CommandResponse: ...
    def set_mode(self, request_id, target_mode, now_s) -> CommandResponse: ...
```

## 6. 시험 항목

| 시험 ID | 검증 항목 | 판정 기준 | 이 저장소의 검증 |
| --- | --- | --- | --- |
| TC-01 | 플랫폼 기능 조회 | 지원 기능 및 버전 정보가 반환되고 미지원 기능이 구분됨 | `test_common_interface.py` (mock) |
| TC-02 | 좌표계 및 단위 | 동일한 입력에 대해 축·부호·단위 규약과 일치 | `test_common_interface.py` (mock) |
| TC-03 | 센서 및 위치추정 | 타임스탬프, frame_id, 유효성 및 변환 관계 확인 | `test_validation.py`, `test_ros_integration.py` (mock, 변환 관계는 미포함) |
| TC-04 | 이동 명령 변환 | 지원 축 및 한계 내 명령을 플랫폼 SDK로 전달; 오류 입력 거부 | `test_common_interface.py` (mock) |
| TC-05 | 정지 및 통신 단절 | 정지 요청 후 상태 확인; 만료 명령 미실행 및 자체 안전 동작 확인 | `test_common_interface.py` (mock) |
| TC-06 | 모듈 교체 | 동일 상위 인터페이스를 유지한 채 플랫폼 어댑터 교체 후 기본 기능 확인 | `test_common_interface.py` (서로 다른 mock 어댑터 2종) |
| TC-07 | 시뮬레이션 및 실기동 | 기능별 로그 및 결과 기록; 플랫폼별 시험 결과 별도 관리 | 이 저장소에서는 수행하지 않음 (플랫폼별 별도 관리) |

이 저장소의 시험은 모두 mock 기반이며, 실제 플랫폼에서의 시험 결과를 대신하지 않습니다.
