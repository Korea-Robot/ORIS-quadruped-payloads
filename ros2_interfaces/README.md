# ROS2 Interfaces & SDK (2026 업데이트)

ORIS 4족보행 로봇 임무장비 플랫폼의 **외부 개발자용 ROS2 인터페이스 명세, 경량 Python SDK, 예제 및 기능 검증 코드**입니다.

| 구분 | 내용 |
| --- | --- |
| GNSS/INS 데이터 취득 인터페이스 | ROS2 토픽 9종 (구독 전용) |
| 자율주행·임무장비 서비스 API | 기능 6종 (activate/deactivate 서비스 쌍, `std_srvs/srv/Empty`) |
| 다기종 로봇 공통 인터페이스 | 논리 인터페이스 IF-01 ~ IF-10, 상태/오류 코드, 시험 항목 TC-01 ~ TC-07 |
| SDK | `oris_payload_sdk` (ROS2 `ament_python` 패키지, Python 3.10+) |
| 문서 | [API Reference](docs/api_reference.md), [공통 인터페이스 명세](docs/common_interface_spec.md), [CHANGELOG](CHANGELOG.md) |

## 1. 공개 범위

이 디렉터리는 **외부에서 로봇 기능을 호출하고 데이터를 받기 위한 클라이언트 측 SW**만 포함합니다.

- 포함: 인터페이스 명세, SDK(구독/서비스 호출 래퍼, 데이터 유효성 검사, 엔드포인트 점검), mock 로봇 노드, 예제, 시험 코드
- 미포함: 로봇 내부 제어·보행, SLAM/경로계획 등 자율주행 알고리즘, AI 모델/가중치, 서비스 서버 측 구현, 센서 원시 데이터, 내부 배포 구성 및 하드웨어 상세

서비스 서버(`/argus_mission_runner/*`, `/argus_builtin_runner/*`)와 GNSS/INS 드라이버는 로봇에서 실행되며 이 저장소에 포함되지 않습니다. SDK는 해당 엔드포인트가 제공되는 로봇 또는 포함된 mock 노드를 대상으로 동작합니다.

## 2. 디렉터리 구조

```
ros2_interfaces/
├── README.md                     # 이 문서
├── CHANGELOG.md
├── docs/
│   ├── api_reference.md          # 토픽/서비스/SDK/CLI 레퍼런스
│   └── common_interface_spec.md  # 다기종 공통 인터페이스 명세
└── oris_payload_sdk/             # ROS2 패키지
    ├── package.xml, setup.py, setup.cfg
    ├── config/oris_sdk.example.yaml
    ├── oris_payload_sdk/
    │   ├── catalog.py            # 15종 엔드포인트 정의 (ROS 비의존)
    │   ├── config.py             # 네임스페이스, timeout, QoS 설정
    │   ├── result.py             # 결과/오류 코드
    │   ├── validation.py         # 데이터 유효성 검사 (ROS 비의존)
    │   ├── gnss.py               # GNSS/INS 구독 (읽기 전용)
    │   ├── services.py           # 서비스 호출 래퍼 + 안전 정책
    │   ├── discovery.py          # 엔드포인트 존재/타입 점검 (읽기 전용)
    │   ├── session.py            # rclpy 노드/실행기 편의 래퍼
    │   ├── common_interface.py   # 공통 인터페이스 데이터 모델, 검증기, 어댑터 추상 클래스, mock
    │   ├── cli.py                # oris_sdk 명령행 도구
    │   └── examples/             # 예제 및 mock 로봇 노드
    └── test/                     # 단위/통합(mock) 시험, flake8/pep257
```

## 3. 요구 사항

| 항목 | 기준 |
| --- | --- |
| ROS2 | **Humble** (Ubuntu 22.04, Python 3.10) 기준. Jazzy(Ubuntu 24.04)에서도 동작 확인 |
| 의존 패키지 | `rclpy`, `rosidl_runtime_py`, `std_srvs`, `sensor_msgs`, `nav_msgs`, `geometry_msgs`, `python3-yaml` |
| MicroStrain 메시지 | `microstrain_inertial_msgs` (공식 배포 패키지, MIT License). GNSS 토픽 4종의 메시지 타입 |

`microstrain_inertial_msgs`는 [LORD-MicroStrain/microstrain_inertial](https://github.com/LORD-MicroStrain/microstrain_inertial)에서 배포하는 공식 패키지이며, 이 저장소는 해당 메시지를 재정의하거나 대체 타입을 사용하지 않습니다. 미설치 시 해당 4개 토픽은 `UNSUPPORTED`로 보고되고, 나머지 기능은 정상 동작합니다.

## 4. 설치

```bash
# 1) ROS2 환경
source /opt/ros/humble/setup.bash

# 2) 워크스페이스에 소스 배치
mkdir -p ~/oris_ws/src && cd ~/oris_ws/src
git clone https://github.com/Korea-Robot/ORIS-quadruped-payloads.git
# 기존 디렉터리(AV_gz_sim 등)에 포함된 빌드 산출물과 섞이지 않도록 SDK 패키지만 빌드합니다.

# 3) 의존성 설치 (MicroStrain 메시지 포함)
cd ~/oris_ws
rosdep install --from-paths src/ORIS-quadruped-payloads/ros2_interfaces --ignore-src -y
#   또는: sudo apt install ros-humble-microstrain-inertial-msgs

# 4) 빌드
colcon build --base-paths src/ORIS-quadruped-payloads/ros2_interfaces --packages-select oris_payload_sdk
source install/setup.bash
```

## 5. 빠른 시작 (mock 로봇, 실제 장비 불필요)

```bash
# 터미널 1: mock 로봇 (합성 데이터 발행 + 서비스 12개 제공, 실제 동작 없음)
ros2 run oris_payload_sdk mock_robot --namespace demo

# 터미널 2
ros2 run oris_payload_sdk oris_sdk list                                   # 15종 목록
ros2 run oris_payload_sdk oris_sdk --namespace demo check                 # 엔드포인트 점검 (읽기 전용)
ros2 run oris_payload_sdk oris_sdk --namespace demo gnss --duration 5     # GNSS 9종 수신 상태
ros2 run oris_payload_sdk oris_sdk --namespace demo call bag_recorder activate            # dry-run
ros2 run oris_payload_sdk oris_sdk --namespace demo call bag_recorder activate --execute  # 실제 호출
```

mock 시나리오: `--scenario normal|no_fix|invalid|stale|partial` (측위 불가, 무효 좌표, 지연 데이터, 일부 엔드포인트 미제공)

### 실제 로봇 대상 사용

로봇과 같은 ROS2 네트워크(`ROS_DOMAIN_ID` 등)에 연결한 뒤 네임스페이스 없이(또는 로봇 네임스페이스를 지정하여) 동일한 명령을 사용합니다. 기본값은 모두 **읽기 전용 또는 dry-run**입니다.

## 6. Python SDK 사용 예

```python
from oris_payload_sdk import OrisSession, SdkConfig

with OrisSession(SdkConfig(namespace='')) as sdk:
    gnss = sdk.gnss()                  # 9종 구독 (읽기 전용)
    sdk.spin_for(3.0)
    fix = gnss.latest('ekf_llh_position')
    if fix and fix.valid:
        print(fix.data['latitude_deg'], fix.data['longitude_deg'])

    r = sdk.services.activate('bag_recorder')                 # dry-run: 존재/타입만 확인
    r = sdk.services.activate('bag_recorder', execute=True)   # 실제 호출
    print(r.code, r.accepted, r.physical_completion)          # OK True NOT_REPORTED
```

예제 프로그램: `gnss_monitor_example`, `service_call_example`, `common_interface_example` ([소스](oris_payload_sdk/oris_payload_sdk/examples))

## 7. 안전 정책

| 규칙 | 설명 |
| --- | --- |
| 기본 dry-run | `execute=True`(CLI `--execute`)가 없으면 서비스를 호출하지 않고 존재/타입만 확인 |
| 운영자 승인 | 로봇·짐벌 이동 가능성이 있는 기능(`solution_map`, `solution_mapping`, `solution_gps`, `gremsy_box`)의 activate는 `operator_approved=True`(CLI `--operator-approved` + 대화형 확인)가 추가로 필요. 없으면 요청을 보내지 않고 `REJECTED_BY_POLICY` 반환 |
| 수락 ≠ 완료 | `std_srvs/Empty` 응답은 서버의 **요청 수락**만 의미. 물리 동작 완료는 보고되지 않으므로(`NOT_REPORTED`) 상태 토픽/현장 확인으로 별도 검증 |
| 오류 처리 | 서비스 없음 `UNAVAILABLE`, 타입 불일치·메시지 미설치 `UNSUPPORTED`, 응답 지연 `TIMEOUT`, 잘못된 인자 `INVALID_ARGUMENT`, 지연 데이터 `STALE` |

SDK의 정책은 클라이언트 측 보호 장치이며 로봇 자체의 안전 기능을 대체하지 않습니다. 실제 로봇에서 이동 관련 기능을 실행할 때는 운용 절차에 따라 안전 요원과 비상정지 수단을 확보하십시오.

## 8. 설정

`--config <yaml>` 또는 환경변수 `ORIS_SDK_CONFIG`로 지정합니다. `ORIS_SDK_NAMESPACE`는 네임스페이스를 덮어씁니다. 예시: [config/oris_sdk.example.yaml](oris_payload_sdk/config/oris_sdk.example.yaml)

| 키 | 기본값 | 설명 |
| --- | --- | --- |
| `namespace` | `''` | 모든 엔드포인트 앞에 붙는 로봇 네임스페이스 (다중 로봇) |
| `wait_for_service_timeout_s` | 2.0 | 서비스 탐색 대기 시간 |
| `service_timeout_s` | 5.0 | 서비스 응답 대기 시간 |
| `stale_after_s` | 2.0 | 수신 시각 − `header.stamp`가 이 값을 넘으면 `STALE` |
| `reliability` | `best_effort` | 구독 QoS (`best_effort`는 reliable 발행자와도 연결됨) |
| `qos_depth` | 10 | 구독 history depth |

## 9. 시험

```bash
cd ~/oris_ws
colcon test --packages-select oris_payload_sdk && colcon test-result --verbose
# 또는 패키지 디렉터리에서: python3 -m pytest test
```

| 시험 파일 | 내용 | ROS 필요 |
| --- | --- | --- |
| `test_catalog.py` | 토픽 9종/서비스 6종 이름·타입·주기 명세 일치, 네임스페이스 | 아니오 |
| `test_config.py` | 설정 로드/검증 | 아니오 |
| `test_validation.py` | TC-03: 타임스탬프, frame_id, 측위 상태, 공분산, NaN/범위 | 아니오 |
| `test_common_interface.py` | TC-01/02/04/05/06 (mock 어댑터) | 아니오 |
| `test_ros_integration.py` | mock 로봇 대상 구독·서비스·dry-run·승인 정책·오류 처리·엔드포인트 점검 | 예 |
| `test_flake8.py`, `test_pep257.py` | 코드 스타일 (ament) | 예 |

모든 시험은 **mock(합성 데이터)** 기반이며 실제 로봇·센서 시험 결과를 의미하지 않습니다.

## 10. 라이선스

이 디렉터리의 코드와 문서는 저장소 루트의 [LICENSE](../LICENSE)(GPL-3.0)를 따릅니다. `microstrain_inertial_msgs` 등 외부 의존 패키지는 각 배포처의 라이선스를 따르며 이 저장소에 포함되어 있지 않습니다.
