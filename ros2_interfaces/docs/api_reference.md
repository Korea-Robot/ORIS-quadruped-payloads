# API Reference — ORIS Payload ROS2 Interfaces

SDK 버전 0.1.0 · ROS2 Humble 기준

- [1. 공통 규약](#1-공통-규약)
- [2. GNSS/INS 토픽 9종](#2-gnssins-토픽-9종)
- [3. 자율주행·임무장비 서비스 6종](#3-자율주행임무장비-서비스-6종)
- [4. 결과 코드](#4-결과-코드)
- [5. Python SDK](#5-python-sdk)
- [6. CLI (`oris_sdk`)](#6-cli-oris_sdk)

## 1. 공통 규약

| 항목 | 규약 |
| --- | --- |
| 엔드포인트 이름 | 아래 표의 절대 이름. 다중 로봇 운용 시 설정의 `namespace`가 앞에 붙음 (`robot1` → `/robot1/gnss/imu/data`) |
| 좌표/단위 | SI 단위, REP-103 (본체 x 전방, y 좌측, z 상방), 위경도는 WGS84 degree |
| 시간 | `header.stamp` = 측정 시각, SDK의 `received_at` = 클라이언트 수신 시각 |
| 주기 | 표의 주기는 인터페이스 명세의 **설정값**이며 측정값이 아님 |
| 읽기/쓰기 | 토픽은 구독 전용. SDK는 어떤 토픽도 발행하지 않음 |

## 2. GNSS/INS 토픽 9종

| # | SDK key | ROS2 토픽 | 주기(설정) | 메시지 타입 | 기능 |
| --- | --- | --- | --- | --- | --- |
| 1 | `gnss1_llh_position` | `/gnss/gnss_1/llh_position` | 2 Hz | `sensor_msgs/msg/NavSatFix` | 원시 위치 |
| 2 | `ekf_llh_position` | `/gnss/ekf/llh_position` | 10 Hz | `sensor_msgs/msg/NavSatFix` | 융합 위치 |
| 3 | `ekf_odometry_earth` | `/gnss/ekf/odometry_earth` | 10 Hz | `nav_msgs/msg/Odometry` | ECEF 오도메트리 |
| 4 | `gnss1_velocity` | `/gnss/gnss_1/velocity` | 2 Hz | `geometry_msgs/msg/TwistWithCovarianceStamped` | ENU 속도 |
| 5 | `imu_data` | `/gnss/imu/data` | 100 Hz | `sensor_msgs/msg/Imu` | 자세 및 관성 정보 |
| 6 | `gnss1_fix_info` | `/gnss/mip/gnss_1/fix_info` | 2 Hz | `microstrain_inertial_msgs/msg/MipGnssFixInfo` | 측위 품질 |
| 7 | `ekf_filter_status` | `/gnss/mip/ekf/status` | 1 Hz | `microstrain_inertial_msgs/msg/MipFilterStatus` | 필터 상태 |
| 8 | `ekf_human_readable_status` | `/gnss/ekf/status` | 1 Hz | `microstrain_inertial_msgs/msg/HumanReadableStatus` | 상태 문자열 |
| 9 | `ekf_gnss_position_aiding_status` | `/gnss/mip/ekf/gnss_position_aiding_status` | 1 Hz | `microstrain_inertial_msgs/msg/MipFilterGnssPositionAidingStatus` | GNSS 보정 상태 |

6~9번은 공식 `microstrain_inertial_msgs` 패키지(MIT License)의 메시지 타입입니다. 필드 정의는 [공식 저장소](https://github.com/LORD-MicroStrain/microstrain_inertial)를 참조하십시오. SDK 요약 필드는 `microstrain_inertial_msgs` 4.10.0 정의로 확인했습니다.

### 2.1 데이터 필드 정의

| 필드 | 단위/형식 | 정의 |
| --- | --- | --- |
| `stamp` / `frame_id` | time / string | 측정 시각, 센서 프레임 식별자 |
| `latitude` / `longitude` | degree | WGS84 위도·경도 |
| `altitude` | m | 고도 (기준은 수신기 설정에 따름, 타원체 등) |
| `fix_status` | enum | `VALID`(유효), `NO_FIX`(미수신), `INVALID`(무효), `UNKNOWN`(미확인) |
| `position_covariance` | m², 3×3 | 수신기 제공 시 ENU 기준. 미제공(`COVARIANCE_TYPE_UNKNOWN`)이면 SDK에서 `None`(unknown) |
| `received_at` | time | 클라이언트(컴퓨팅 장치)의 수신 시각 |

### 2.2 SDK 유효성 검사 (`Sample.issues`)

| 대상 | 검사 |
| --- | --- |
| 공통 | header 존재, `stamp` ≠ 0, `received_at − stamp > stale_after_s` → `STALE`, 미래 시각, 표준 메시지의 `frame_id` 공백 |
| NavSatFix | `status`: −1 → `NO_FIX`, 0/1/2 → 좌표 유한·범위 내면 `VALID` 아니면 `INVALID`, 그 외(−2 `STATUS_UNKNOWN` 포함) → `UNKNOWN`. `VALID` 외에는 모두 issue로 보고(`valid = False`)되므로 위치로 사용하지 말 것; 고도 유한; 공분산 형식·음수 분산 |
| Imu | `orientation_covariance[0] == −1`이면 자세 미제공으로 간주, 아니면 쿼터니언 정규화(±0.01); 각속도·가속도 유한 |
| Odometry | 위치 유한, 쿼터니언 정규화, `child_frame_id` 공백 |
| TwistWithCovarianceStamped | 선속도·각속도 유한 |
| MipGnssFixInfo | `fix_type` 0~6 범위 (`FIX_3D`, `FIX_2D`, `FIX_TIME_ONLY`, `FIX_NONE`, `FIX_INVALID`, `FIX_RTK_FLOAT`, `FIX_RTK_FIXED`) |

### 2.3 SDK 요약 데이터 (`Sample.data`)

| 메시지 | 키 |
| --- | --- |
| NavSatFix | `fix_status`, `navsat_status`, `latitude_deg`, `longitude_deg`, `altitude_m`, `position_covariance_type`, `position_covariance_m2` |
| Odometry | `position_m`, `orientation_xyzw`, `linear_velocity_m_s`, `angular_velocity_rad_s`, `child_frame_id` |
| TwistWithCovarianceStamped | `linear_m_s`, `angular_rad_s` |
| Imu | `orientation_xyzw`(미제공 시 `None`), `angular_velocity_rad_s`, `linear_acceleration_m_s2` |
| MipGnssFixInfo | `fix_type`, `num_sv`, `sbas_used`, `dgnss_used` |
| MipFilterStatus | `filter_state`, `dynamics_mode` (장치 계열별 의미가 달라 원시값 제공) |
| HumanReadableStatus | `gnss_state`, `dual_antenna_fix_type`, `filter_state`, `status_flags`, `continuous_bit_flags` (장치 시리얼 등 식별 정보는 제외) |
| MipFilterGnssPositionAidingStatus | `receiver_id`, `time_of_week_s`, `no_fix`, `config_error`, `differential`, `integer_fix`, `tight_coupling` |

## 3. 자율주행·임무장비 서비스 6종

모든 서비스 타입은 `std_srvs/srv/Empty`이며, activate/deactivate 쌍을 기능 1종으로 집계합니다.

| # | SDK key | activate / deactivate | 기능 | 물리 동작 가능성 |
| --- | --- | --- | --- | --- |
| 1 | `solution_map` | `/argus_mission_runner/activate_solution_map`<br>`/argus_mission_runner/deactivate_solution_map` | 지도 기반 자율주행 | 있음 (로봇 이동) |
| 2 | `solution_mapping` | `/argus_mission_runner/activate_solution_mapping`<br>`/argus_mission_runner/deactivate_solution_mapping` | LiDAR 기반 SLAM | 있음 (운용 모드 전환) |
| 3 | `solution_gps` | `/argus_mission_runner/activate_solution_gps`<br>`/argus_mission_runner/deactivate_solution_gps` | GPS 기반 자율주행 | 있음 (로봇 이동) |
| 4 | `device_manager` | `/argus_builtin_runner/activate_device_manager`<br>`/argus_builtin_runner/deactivate_device_manager` | 장치 상태 점검 및 관리 | 없음 |
| 5 | `bag_recorder` | `/argus_builtin_runner/activate_bag_recorder`<br>`/argus_builtin_runner/deactivate_bag_recorder` | ROS bag 데이터 기록 | 없음 (기록 데이터 취급 주의) |
| 6 | `gremsy_box` | `/argus_builtin_runner/activate_gremsy_box`<br>`/argus_builtin_runner/deactivate_gremsy_box` | 카메라 짐벌 제어 인터페이스 실행 | 있음 (짐벌 구동) |

### 3.1 호출 의미

- `Empty` 응답 수신 = 서버가 요청을 **수락(처리)** 했음 → `ServiceCallResult.accepted = True`
- 기능의 실제 동작 완료/성공 여부는 서비스가 보고하지 않음 → `physical_completion = NOT_REPORTED`
- 요청이 전송된 경우(`OK`, `TIMEOUT`, `INTERNAL_ERROR`) `physical_completion`은 항상 `NOT_REPORTED`, 전송하지 않은 경우(`DRY_RUN`, `REJECTED_BY_POLICY`, `UNAVAILABLE` 등)는 `NOT_REQUESTED`입니다.
- 응답 시간 초과(`TIMEOUT`) 시에도 서버에서 요청이 처리되었을 수 있으므로, 재시도 전에 상태를 확인하십시오.
- `execute`/`operator_approved`는 `True`일 때만 유효하며, 그 외 값은 거짓으로 취급합니다.

### 3.2 호출 정책

| 조건 | 결과 |
| --- | --- |
| `execute=False` (기본) | 서비스 존재·타입만 확인하고 호출하지 않음 → `DRY_RUN` (없으면 `UNAVAILABLE`) |
| `execute=True`, 물리 동작 가능 기능의 activate, `operator_approved=False` | 요청을 보내지 않음 → `REJECTED_BY_POLICY` |
| `execute=True`, 정책 통과 | 호출 → `OK` / `TIMEOUT` / `INTERNAL_ERROR` |
| deactivate | `execute=True`만 필요 (안전 방향 동작) |

## 4. 결과 코드

| 코드 | 출처 | 의미 |
| --- | --- | --- |
| `OK` | 공통 명세 | 수락 / 정상 |
| `UNSUPPORTED` | 공통 명세 | 지원하지 않는 기능 (메시지 패키지 미설치, 타입 불일치, 미지원 축/모드) |
| `INVALID_ARGUMENT` | 공통 명세 | 범위 또는 형식 오류 (토픽 데이터 유효성 실패 포함) |
| `STALE` | 공통 명세 | 만료 또는 역순 명령, 지연된 데이터 |
| `NOT_READY` | 공통 명세 | 운용 불가 / 아직 데이터 미수신 |
| `INTERNAL_ERROR` | 공통 명세 | 내부 처리 실패 (서비스 호출 예외 등) |
| `DRY_RUN` | SDK | dry-run으로 호출하지 않음 |
| `UNAVAILABLE` | SDK | 엔드포인트를 ROS 그래프에서 찾을 수 없음 (연결 불가) |
| `TIMEOUT` | SDK | 응답 시간 초과 |
| `REJECTED_BY_POLICY` | SDK | 안전 정책(운영자 승인 없음)으로 전송하지 않음 |

## 5. Python SDK

```python
import oris_payload_sdk as oris
```

### 5.1 `SdkConfig`

| 메서드/필드 | 설명 |
| --- | --- |
| `SdkConfig(namespace='', wait_for_service_timeout_s=2.0, service_timeout_s=5.0, stale_after_s=2.0, reliability='best_effort', qos_depth=10)` | 값 검증(시간은 양의 유한값, `qos_depth`는 양의 정수), 잘못된 값·YAML 형식 오류는 `ValueError` |
| `SdkConfig.load(path=None)` | `path` → `$ORIS_SDK_CONFIG` → 기본값 순. `$ORIS_SDK_NAMESPACE`가 네임스페이스를 덮어씀 |
| `SdkConfig.from_yaml(path)`, `from_mapping(dict)` | 최상위 `oris_sdk:` 섹션 허용, 알 수 없는 키는 오류 |
| `resolve(name)` | 네임스페이스가 적용된 엔드포인트 이름 |

### 5.2 `OrisSession(config=None, node_name='oris_sdk_client')`

rclpy 노드·실행기를 소유하는 컨텍스트 매니저. `rclpy`가 초기화되지 않았으면 초기화/종료까지 담당합니다.

| 멤버 | 설명 |
| --- | --- |
| `gnss(keys=None, callback=None) -> GnssMonitor` | GNSS 모니터 생성 (`keys=None`이면 9종) |
| `services: MissionServices` | 서비스 래퍼 |
| `spin_for(seconds)` | 콜백 처리 |
| `check_endpoints(discovery_wait_s=2.0) -> list[EndpointCheck]` | 15종(토픽 9 + 서비스 이름 12 = 21개 항목) 존재·타입 점검, 읽기 전용 |
| `node`, `executor`, `config` | 기존 애플리케이션과 통합 시 사용 |

### 5.3 `GnssMonitor(node, config=None, keys=None, callback=None)`

기존 rclpy 노드에 붙여 쓸 수 있습니다. 메시지 패키지가 없으면 해당 토픽은 구독하지 않고 `UNSUPPORTED`로 표시합니다.

| 메서드 | 반환 |
| --- | --- |
| `latest(key) -> Sample \| None` | 최근 샘플 |
| `status() -> list[TopicStatus]` | `code`, `reason`, `count`, `invalid_count`, `observed_rate_hz`, `nominal_rate_hz` |
| `unsupported() -> list[TopicStatus]` | 사용할 수 없는 토픽 |
| `destroy()` | 구독 해제 |

`Sample`: `topic_key`, `stamp_s`, `frame_id`, `received_at_s`, `age_s`, `data`, `issues`, `valid`

`TopicStatus.code`: 최근 샘플 기준으로 `OK`, `STALE`(지연), `NOT_READY`(미수신 또는 측위 불가 `NO_FIX`), `INVALID_ARGUMENT`(그 밖의 유효성 실패), 또는 `UNSUPPORTED`(메시지 패키지 미설치)

### 5.4 `MissionServices(node, config=None, executor=None)`

| 메서드 | 설명 |
| --- | --- |
| `activate(key, *, execute=False, operator_approved=False)` | 기능 활성화 |
| `deactivate(key, *, execute=False)` | 기능 비활성화 |
| `call(key, action, *, execute=False, operator_approved=False)` | 일반 호출 |

반환 `ServiceCallResult`: `function`, `action`, `endpoint`, `code`, `accepted`, `physical_completion`, `message`, `elapsed_s`, `ok`

동기 호출은 내부에서 `rclpy.spin_until_future_complete`를 사용하므로, 노드가 이미 다른 스레드의 실행기에서 spin 중이면 해당 실행기를 `executor`로 전달하거나 별도 노드를 사용하십시오.

### 5.5 `check_endpoints(node, config=None, discovery_wait_s=2.0, spin=None)`

반환 `EndpointCheck`: `kind`, `key`, `name`, `expected_type`, `code`(`OK`/`UNAVAILABLE`/`UNSUPPORTED`), `advertised_types`, `local_type_available`, `message`

### 5.6 공통 인터페이스 (`oris_payload_sdk.common_interface`)

[공통 인터페이스 명세](common_interface_spec.md) 참조. `Capabilities`, `RobotState`, `RobotMode`, `VelocityCommand`, `CommandResponse`, `CommandGate`, `PlatformAdapter`(추상), `MockPlatformAdapter`(시뮬레이션 전용), `INTERFACES`

### 5.7 카탈로그 (`oris_payload_sdk.catalog`, ROS 비의존)

`GNSS_TOPICS`, `SERVICE_FUNCTIONS`, `get_topic(key)`, `get_service_function(key)`, `resolve_name(namespace, name)`

## 6. CLI (`oris_sdk`)

```
ros2 run oris_payload_sdk oris_sdk [--config FILE] [--namespace NS] <command>

  list  [--json]                                   15종 목록 (ROS 통신 없음)
  check [--wait S] [--json]                        엔드포인트 점검 (읽기 전용)
  gnss  [--duration S] [--topics KEY ...] [--json] [-v]   GNSS 수신 상태 (읽기 전용)
  call  FUNCTION {activate,deactivate} [--execute] [--operator-approved] [--yes]
```

종료 코드: `0` 정상(또는 `DRY_RUN`), `1` 점검/호출 실패, `2` 설정·인자 오류

`call ... activate --execute --operator-approved`는 터미널에서 기능 이름을 다시 입력해야 실행됩니다(`--yes`로 생략 가능, 비대화형 환경에서는 플래그만으로 승인).

### mock 로봇 (`mock_robot`)

```
ros2 run oris_payload_sdk mock_robot [--namespace NS] [--scenario normal|no_fix|invalid|stale|partial] [--rate-scale X]
```

합성 데이터만 발행하고 서비스 요청은 로그로만 기록합니다. 실제 장비를 제어하지 않습니다.
