---
name: maps
description: 무료 공개 지도 데이터로 지오코딩·주변 검색·경로·시간대를 조회한다.
triggers: ["maps", "geocoding", "places", "routing", "distance", "directions", "nearby", "지도"]
version: 1
enabled: true
created: 2026-12-16
updated: 2026-12-16
use_count: 0
source: builtin
---

## 준비물
- `skills/maps/scripts/maps_client.py` 스크립트 — Python 3.8+, 표준 라이브러리만 사용
- 준비물이 없으면 이 스킬 대신 다른 방법으로 시도하고, 사용자에게 무엇이 필요한지 알려 준다.
- 브로콜리 기본 스킬(MIT)을 브로콜리용으로 옮긴 스킬이에요. 도구 이름은 브로콜리 도구로 바꿨어요.

## 브로콜리 도구 이름
- 셸 명령: shell_exec · 파일 읽기: fs_read · 폴더 목록: fs_list · 파일 검색: fs_search
- 파일 쓰기: fs_write · 파일 삭제: fs_delete · 웹 검색: web_search · 페이지 읽기: fetch_url
- 내 자료 검색: kb_search · 질문: ask_user · 이 앱에 없는 도구는 '(이 앱에서는 생략)'으로 표시했어요.

# 지도 (Maps)

무료 공개 데이터로 위치 정보를 조회한다. 명령 8개, POI 카테고리 46개, 의존성 없음(Python 표준 라이브러리만), API 키 불필요.

데이터 출처: OpenStreetMap/Nominatim, Overpass API, OSRM, TimeAPI.io.

이 스킬은 이전 `find-nearby` 스킬을 대체한다. `find-nearby`의 모든 기능은 아래 `nearby` 명령에 포함되며, 같은 `--near "<place>"` 단축과 다중 카테고리 지원을 쓴다.

## 사용 시점

- 사용자가 Telegram 위치 핀(메시지의 위도/경도)을 보내면 → `nearby`
- 지명의 좌표를 원하면 → `search`
- 좌표의 주소를 원하면 → `reverse`
- 주변 음식점·병원·약국·호텔 등을 찾으면 → `nearby`
- 운전·도보·자전거 거리나 이동 시간을 원하면 → `distance`
- 두 장소 사이 턴바이턴 길찾기를 원하면 → `directions`
- 위치의 시간대 정보를 원하면 → `timezone`
- 지리 영역 안의 POI를 검색하려면 → `area` + `bbox`

## 한국 대중교통(버스·지하철) 길찾기 — 예외

- 한국 내 버스·지하철·대중교통 길찾기(예: "강남역에서 서울역 가는 지하철", "버스로 가는 길")는 `skills/maps/scripts/maps_client.py`(OSM/OSRM)를 실행하지 않는다. OSRM은 대중교통 경로를 제공하지 않는다.
- 이런 질문은 스킬 파일을 더 뒤지거나 `shell_exec`를 쓰지 말고 바로 `web_search`로 조회한다(예: `web_search("서울 강남역에서 서울역 가는 지하철 경로")`). 필요하면 `web_search` 1~2회와 `fetch_url` 한 번으로 끝낸다.
- 운전·도보·자전거 길찾기, 장소 검색, 좌표 변환 등만 이 스크립트를 쓴다.

## 번들 스크립트 경로 — 데이터 폴더 상대경로만

- 모든 예제의 `MAPS`는 현재 브로콜리 데이터 폴더 기준 상대경로 `skills/maps/scripts/maps_client.py` 하나만 쓴다. (`MAPS=skills/maps/scripts/maps_client.py`)
- 다른 앱이나 옛 브로콜리 홈 폴더 같은 외부 경로를 참조하거나 실행하지 않는다. 번들 스크립트는 항상 현재 브로콜리 데이터 폴더의 `skills/` 상대경로만 쓴다.
- 작업 폴더가 달라 상대경로가 바로 안 되면 데이터 폴더의 `skills/maps/scripts/maps_client.py` 위치를 확인해 같은 `skills/...` 경로만 사용한다.

## 사전 요구사항

Python 3.8+ (표준 라이브러리만 — pip 설치 불필요).

스크립트 경로: `skills/maps/scripts/maps_client.py`

## 명령

```bash
MAPS=skills/maps/scripts/maps_client.py
```

### search — 지명 지오코딩

```bash
python $MAPS search "Eiffel Tower"
python $MAPS search "1600 Pennsylvania Ave, Washington DC"
```

반환: 위도, 경도, 표시 이름, 유형, 경계 상자, 중요도 점수.

### reverse — 좌표를 주소로

```bash
python $MAPS reverse 48.8584 2.2945
```

반환: 전체 주소 구성(도로, 도시, 주/지역, 국가, 우편번호).

### nearby — 카테고리로 장소 찾기

```bash
# 좌표 기준 (예: Telegram 위치 핀)
python $MAPS nearby 48.8584 2.2945 restaurant --limit 10
python $MAPS nearby 40.7128 -74.0060 hospital --radius 2000

# 주소 / 도시 / 우편번호 / 랜드마크 기준 — --near 가 자동 지오코딩
python $MAPS nearby --near "Times Square, New York" --category cafe
python $MAPS nearby --near "90210" --category pharmacy

# 여러 카테고리를 한 쿼리로 병합
python $MAPS nearby --near "downtown austin" --category restaurant --category bar --limit 10
```

카테고리 46개: `restaurant`, `cafe`, `bar`, `hospital`, `pharmacy`, `hotel`, `guest_house`, `camp_site`, `supermarket`, `atm`, `gas_station`, `parking`, `museum`, `park`, `school`, `university`, `bank`, `police`, `fire_station`, `library`, `airport`, `train_station`, `bus_stop`, `church`, `mosque`, `synagogue`, `dentist`, `doctor`, `cinema`, `theatre`, `gym`, `swimming_pool`, `post_office`, `convenience_store`, `bakery`, `bookshop`, `laundry`, `car_wash`, `car_rental`, `bicycle_rental`, `taxi`, `veterinary`, `zoo`, `playground`, `stadium`, `nightclub`.

각 결과에는 `name`, `address`, `lat`/`lon`, `distance_m`, `maps_url`(클릭 가능한 Google Maps 링크), `directions_url`(검색 지점에서 시작하는 Google Maps 길찾기), 가능한 경우 승격 태그 — `cuisine`, `hours`(opening_hours), `phone`, `website`가 포함된다.

### distance — 이동 거리와 시간

```bash
python $MAPS distance "Paris" --to "Lyon"
python $MAPS distance "New York" --to "Boston" --mode driving
python $MAPS distance "Big Ben" --to "Tower Bridge" --mode walking
```

모드: driving(기본), walking, cycling. 도로 거리, 소요 시간, 비교용 직선 거리를 반환한다.

### directions — 턴바이턴 길찾기

```bash
python $MAPS directions "Eiffel Tower" --to "Louvre Museum" --mode walking
python $MAPS directions "JFK Airport" --to "Times Square" --mode driving
```

번호가 붙은 단계를 안내 문구, 거리, 시간, 도로명, maneuver 유형(turn, depart, arrive 등)과 함께 반환한다.

### timezone — 좌표의 시간대

```bash
python $MAPS timezone 48.8584 2.2945
python $MAPS timezone 35.6762 139.6503
```

반환: 시간대 이름, UTC 오프셋, 현재 현지 시각.

### area — 장소의 경계 상자와 면적

```bash
python $MAPS area "Manhattan, New York"
python $MAPS area "London"
```

반환: 경계 상자 좌표, km 단위 너비/높이, 대략 면적. `bbox` 명령의 입력으로 쓴다.

### bbox — 경계 상자 안 검색

```bash
python $MAPS bbox 40.75 -74.00 40.77 -73.98 restaurant --limit 20
```

지리 사각형 안의 POI를 찾는다. 지명의 경계 상자 좌표는 먼저 `area`로 얻는다.

## Telegram 위치 핀 다루기

사용자가 위치 핀을 보내면 메시지에 `latitude:`와 `longitude:` 필드가 들어 있다. 이를 추출해 `nearby`에 바로 넘긴다:

```bash
# 사용자가 36.17, -115.14 핀을 보내고 근처 카페를 찾아 달라고 한 경우
python $MAPS nearby 36.17 -115.14 cafe --radius 1500
```

결과는 번호 목록으로 이름, 거리, `maps_url` 필드를 함께 제시해 채팅에서 바로 열 수 있는 링크를 준다. "지금 열었나?" 질문에는 `hours` 필드를 확인하고, 없거나 불명확하면 `web_search`로 확인한다. OSM 영업시간은 커뮤니티가 관리해 항상 최신은 아니다.

## 워크플로 예시

**"콜로세움 근처 이탈리안 레스토랑 찾기":**
1. `nearby --near "Colosseum Rome" --category restaurant --radius 500` — 한 명령으로 자동 지오코딩

**"보낸 위치 핀 근처에 뭐가 있나?":**
1. Telegram 메시지에서 위도/경도 추출
2. `nearby LAT LON cafe --radius 1500`

**"호텔에서 컨퍼런스 센터까지 어떻게 걸어가나?":**
1. `directions "Hotel Name" --to "Conference Center" --mode walking`

**"시애틀 다운타운에 음식점 뭐가 있나?":**
1. `area "Downtown Seattle"` → 경계 상자 획득
2. `bbox S W N E restaurant --limit 30`

## 주의점

- Nominatim ToS: 초당 최대 1요청(스크립트가 자동 처리)
- `nearby`는 위도/경도 또는 `--near "<address>"` 중 하나가 필요하다
- OSRM 경로 커버리지는 유럽과 북미가 가장 좋다
- Overpass API는 피크 시간에 느릴 수 있다. 스크립트가 미러 사이에서 자동 폴백한다(overpass-api.de → overpass.kumi.systems)
- `distance`와 `directions`는 목적지에 `--to` 플래그를 쓴다(위치 인자 아님)
- 우편번호만으로 전 세계에서 결과가 모호하면 국가/주를 함께 적는다

## 검증

```bash
python skills/maps/scripts/maps_client.py search "Statue of Liberty"
# 위도 ~40.689, 경도 ~-74.044가 나와야 한다

python skills/maps/scripts/maps_client.py nearby --near "Times Square" --category restaurant --limit 3
# Times Square 반경 ~500m 안의 음식점 목록이 나와야 한다
```
