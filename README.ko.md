[English](README.md) | 한국어

# 스킬 강화 (skill-tempering)

**무기처럼 내 스킬을 강화한다.**

정확도, 속도, 토큰, 굳히기. 한 단계씩 통과해야 다음으로 갑니다.

이미 있는 스킬을 8단계로 강화하는 순서입니다. 1~4단계에서 기준을 정하고, 확인에서 나온 문제를 고칩니다. 속도와 토큰은 이유를 적고 건너뛸 수 있습니다. 실패해도 스킬이 깨지지 않도록 고치기 전 판을 복사해 둡니다. AI 코딩 에이전트 하나면 됩니다.

| 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 기준 | 첫 실제 실행 | 수정 | 확인 | 정확도 | 속도, 토큰 | 반복 | 굳히기 |

- 같은 사례 모음으로 변경이 도움이 됐는지, 무엇을 망가뜨렸는지 확인합니다.
- 일부러 만든 틀린 답을 섞어 채점하는 쪽도 시험합니다.
- 언제 멈출지 판단합니다.

방법 하나하나는 새로운 것이 아니며 다른 도구에도 있습니다. 스킬을 자동으로 고쳐 주는 도구를 찾는다면 [관련 도구](#관련-도구)를 참고합니다.

스크립트는 Python 3.9 이상과 표준 라이브러리를 사용합니다. 모델을 호출하지 않으며 데이터베이스, 계정, 네트워크를 사용하지 않습니다. 모델이 할 일은 같은 에이전트의 새 세션에서 진행합니다.

## 5분 안에 해 보기

셸 명령은 macOS, Linux, WSL용입니다. 저장소의 최상위 폴더에서 실행해 가상의 회의 기록으로 확인 절차를 연습합니다.
아직 없는 폴더와 파일 이름을 사용합니다. 이미 있는 폴더에 `cp -R`을 다시 실행하면 그 폴더 안에 복사본이 생깁니다.

1. 포함된 사례 모음을 확인하고 예제를 복사한 뒤 입력을 따로 내보냅니다.

   ```sh
   python3 scripts/temper.py check examples/meeting-todos/work
   cp -R examples/meeting-todos my-practice
   mkdir my-practice-session
   cp -R my-practice/skill my-practice-session/skill
   python3 scripts/temper.py export my-practice/work my-practice-session/my-practice-inputs
   ```

   실행하면 아래 두 줄이 나옵니다. `<fingerprint>` 자리에는 봉인된 사례 모음의 SHA-256 해시가 표시됩니다.

   ```text
   ok meeting-todos@v1 <fingerprint>
   exported 8 inputs; 3 planted answers are for the grader
   ```

   함정 세 개는 내보내기에서 빠지므로 입력 ID 번호가 연속으로 이어지지 않습니다.

2. `my-practice-session` 폴더에서 에이전트의 새 세션을 열고 아래 문장을 붙여넣습니다.

   > `skill/SKILL.md`와 `my-practice-inputs/<id>/notes.txt`만 읽습니다.
   > 입력 id마다 `my-practice-answers/<id>.json`을 작성합니다. 각 파일에는 JSON 배열만 넣습니다.

3. 저장소의 최상위 폴더에서 답을 채점합니다.

   ```sh
   python3 my-practice/grade.py my-practice/work/testset my-practice-session/my-practice-answers --out my-practice-results.json
   ```

   채점기는 점수와 틀린 항목의 ID를 터미널에 표시합니다. 예를 들면 `cases right 5/8; wrong: m01 m02 m06; planted answers accepted: none`처럼 나옵니다.
   `N`에는 고치기로 한 서로 다른 문제의 수를 넣습니다. 여러 오답이 한 문제에서 나올 수 있습니다. 목표에서 허용하는 오답이 있으면 `--note 'allowed misses: <이유>'`를 붙입니다.

   사례 모음의 점수를 기록하기 전에 별도의 가상 기록으로 2단계를 연습합니다. 초안 스킬에 “Meeting date: 2026-04-01. The team discussed colors and made no decisions.”를 주면 예시 정답은 `[]`입니다. 맞으면 `C`에 1을, 틀리면 0을 넣고, `D`에는 결함 수를 넣습니다.

   ```sh
   python3 scripts/temper.py add my-practice/work --step 2 --skill my-practice/skill --defects D --real practice --correct C --total 1
   python3 scripts/temper.py add my-practice/work --step 4 --skill my-practice/skill --defects N --results my-practice-results.json
   python3 scripts/temper.py show my-practice/work
   ```

   `ok` 판정은 전에 맞았던 항목이 이번에 틀린 경우가 없다는 뜻일 뿐이므로, 사례 모음의 첫 기록은 3/8이어도 항상 `ok`입니다.

4. 틀린 사례를 읽습니다. `my-practice/work/CRITERIA.md`에서 스킬에 빠진 규칙 하나를 찾습니다. `my-practice/skill`을 `my-practice-skill-before`에 복사해 두고, 그 규칙을 다른 사례에도 적용할 수 있게 `my-practice/skill/SKILL.md`에 적습니다. 수정한 파일을 `my-practice-session/skill/SKILL.md`에 복사합니다. 새 세션에서 2번을 반복하되, 붙여넣는 문장의 `my-practice-answers`를 `my-practice-answers-2`로 바꿉니다. 다시 채점하고 `--step 4 --change "..."`로 결과를 기록합니다. `N`에는 남은 문제 수를, `"..."`에는 추가한 규칙을 넣습니다.

   ```sh
   python3 my-practice/grade.py my-practice/work/testset my-practice-session/my-practice-answers-2 --out my-practice-results-2.json
   ```

   ```sh
   python3 scripts/temper.py add my-practice/work --step 4 --skill my-practice/skill --defects N --results my-practice-results-2.json --change "..."
   python3 scripts/temper.py show my-practice/work
   ```

모델이 잘 풀거나 운이 좋으면 첫 실행에서 모든 사례를 맞힐 수도 있습니다. 그때는 내 스킬에 적용해 봅니다.

기록에 `regressed`가 나오면 아래 표의 3단계(수정)로 돌아갑니다.

예제를 실행한 결과는 [meeting-todos README](examples/meeting-todos/README.md)에 있습니다.

함정에 `fail`이 나오면 제대로 채점한 것입니다. 일부러 넣은 오답이 걸러졌다는 뜻입니다. 예제 채점기는 정답과 정확히 비교하므로 세 오답을 항상 걸러냅니다. 함정은 모델 채점기가 오답을 받아들이는지 확인하는 데 쓰입니다.

연습을 마치면 `my-practice`, `my-practice-session`, `my-practice-skill-before` 폴더와 `my-practice-results*.json` 파일을 삭제합니다. Git은 이 연습 파일들을 무시합니다.

## 내 스킬에 적용하기

이 폴더를 Claude Code에서는 `~/.claude/skills/skill-tempering`에, Codex에서는 `~/.agents/skills/skill-tempering`에 복사합니다. 에이전트에게 내 스킬에 skill-tempering을 적용해 달라고 요청합니다. 명령은 [SKILL.md](SKILL.md), 처음 사례 모음을 봉인하는 방법은 [매니페스트 예제](references/test-set.md)를 참고합니다.

작업 폴더는 스킬 폴더 밖에 둡니다. 아래에서 `temper`는 `python3 <스킬 폴더>/scripts/temper.py`를 뜻합니다. `temper init WORK --set NAME`을 실행하고 기준과 매니페스트를 채운 뒤, 입력을 내보내기 전에 `temper seal WORK`를 실행합니다. 사례 다섯 개 정도와 함정 하나로 시작합니다. 실제 실패가 발견될 때마다 추가해 전체 항목을 10~50개 정도로 늘립니다.

| 단계 | 할 일 |
| --- | --- |
| 1. 기준 | 자료를 열기 전에 파일 이름이나 날짜로 고릅니다. 2단계와 마지막 실행에 쓸 자료를 하나씩, 가능하면 예비 자료도 따로 둡니다. 마지막 실행에 쓸 자료는 그때까지 열어 보지 않습니다. `CRITERIA.md`의 일곱 항목을 채웁니다. |
| 2. 첫 실제 실행 | 실제 자료로 실행해 반복 번호 0에 기록한 뒤, 스킬을 수정하지 않고 바로 4단계로 갑니다. |
| 3. 수정 | 첫 점수를 기록한 뒤 스킬을 복사해 두고 한 가지를 바꿉니다. |
| 4. 확인 | 반복 번호 1에는 수정 전 스킬의 점수를 기록합니다. 새 세션에서 답을 작성하고 스크립트나 또 다른 새 세션에서 채점합니다. |
| 5. 정확도 | 결함이 없는 확인 결과를 비교 기준으로 기록합니다. 스킬을 바꾸지 않았다면 같은 결과를 씁니다. 여기서 시간과 토큰 수를 기록합니다. |
| 6-1. 속도 | 같은 사례 모음으로 시간을 재거나 생략 이유를 적습니다. |
| 6-2. 토큰 | 같은 사례 모음으로 토큰 수를 재거나 생략 이유를 적습니다. 속도가 중요하다면 시간을 적지 않았거나 결함 없는 직전 속도 측정보다 10% 넘게 느려졌을 때 결함 없는 속도 측정이 새로 필요합니다. |
| 7. 반복 | 미해결 결함이 없고 멈춤 조건을 충족하면 측정한 스킬로 따로 둔 실제 자료를 한 번 실행합니다. 멈춘 이유는 `STOP.md`에 적습니다. 예산이 다했는데 결함이 남았다면 그 결함을 적고 '강화 안 됨'으로 끝냅니다. |
| 8. 굳히기 | 다음 도구가 스킬 지문을 확인하는 방법을 적고 두 가지 시험을 실행합니다. |

첫 점수를 기록한 뒤에는 필요한 만큼 3단계와 4단계를 번갈아 진행합니다. 5, 6, 7단계에서 이전에 맞던 항목이 틀리면 3단계로 돌아갑니다. 한 가지를 바꿀 때마다 같은 사례 모음으로 다시 실행합니다.

답을 작성하는 세션에는 스킬과 입력만 보여 줍니다. 정답과 정확히 비교할 수 있다면 스크립트로 채점합니다. 그 외에는 같은 모델의 또 다른 새 세션에서 채점합니다. 채점 세션에는 기준의 2절 본문과 누가 썼는지, 어떤 항목인지 가린 입력·답 쌍만 주고, 일부러 틀린 답을 표시 없이 섞습니다. 같은 입력을 쓰는 함정과 실제 실행의 채점 방법은 [사례 모음 안내](references/test-set.md)를 참고합니다. 스킬을 작성한 세션은 스킬을 고칩니다. 고정된 사례 모음의 채점 결과는 모든 항목에 `"pass"` 또는 `"fail"`을 넣은 JSON 객체 하나로 만듭니다.

## +8 뒤 실전 기록

실제 일에 쓰기 전에 `CRITERIA.md` 3절에 계획을 적습니다. `--start`로 시작, `--result`로 결과를 남깁니다. 계획에 적은 차례에는 앞 판과 새 판의 답을 섞고 어느 쪽인지 가린 뒤 `--compare`로 판정을 남깁니다. 모델이 하나면 새 세션에서 판정합니다. [실전 기록 안내](references/field.md)

`temper field WORK --lang ko`를 실행하거나 스킬 트리의 +8 옆을 봅니다. 실전에서 실패하면 놓친 흠을 다음 시험 세트에 넣고 3단계로 돌아갑니다.

## 스킬 트리

`temper tree --lang ko`를 실행하면 연결한 스킬이 어디까지 통과했고 다음에 무엇을 할지 볼 수 있습니다. 파일은 읽기만 합니다. `--dir DIR`로 찾을 곳을 더하고, `--branch 글쓰기`로 한 가지만 보거나, `--all`로 모두 펴서 설치 위치를 볼 수 있습니다.

```text
├─ 자료
│  ├─ kpi-summary      +3  [###.....]  결함 없는 확인이 필요 (지금 5/8, 결함 2)
│  └─ csv-cleanup      +8  [########]  8단계까지 통과 · 마법사 2/5 · 소환수 1
```

`~/.config/skill-tempering/tree.json`의 `my_jobs`에 [jobs.json](jobs.json)의 직업 키를 적습니다. `--map FILE`로 다른 파일을 읽을 수 있습니다. 목록은 비워 두어도 됩니다. 고른 직업의 가지를 먼저 보여 줍니다. 칭호는 재미로 보는 것이며 +8인 스킬을 셉니다. +8?는 다시 재어 통과하면 셉니다.

직업을 더하려면 `jobs`에 항목을 만들고 `my_jobs`에 그 키를 적습니다. `skills`에는 스킬 폴더 이름을 키로 씁니다. 이름이 같은 스킬이 두 개라면 경로를 씁니다. `work`에 상대 경로를 쓰면 이 파일이 있는 폴더를 기준으로 찾습니다.

```json
{
  "my_jobs": ["scribe", "lawyer"],
  "jobs": {"lawyer": {"name": {"ko": "변호사"}, "branches": ["writing"]}},
  "skills": {"weekly-report": {"branch": "writing", "work": "~/tempering/weekly-report"}}
}
```

기본 직업에 더하고 싶다면 [jobs.json](jobs.json)의 `jobs`에도 같은 `"lawyer"` 항목을 더해 제안해 주세요. 이름은 `"name": {"ko": "변호사", "en": "Lawyer"}`처럼 두 언어로 적습니다.

다른 모델이 판정했다면 `temper add … --judge grok --judge gemini --judge muse-app`으로 기록합니다. 이름은 `runs/`에만 남습니다. 트리는 지금 스킬의 지문과 같은 기록에서 알려진 이름을 한 번씩 셉니다. 채점 대본만 썼으면 적지 않습니다.

## 강화 마법사 다섯

스킬 강화는 마법사 한 명으로도 충분합니다. 속성이 다른 마법사를 더 부르면 서로 놓친 것을 잡아 줄 수 있어 더 탄탄해집니다.

| 불 | 물 | 바람 | 땅 | 번개 |
|---|---|---|---|---|
| Claude | Muse | Gemini | Grok | Codex |

부르는 때는 4단계 확인과 마지막 확인입니다. 스킬을 고친 쪽이 아닌 다른 모델에게 [판정할 자료](references/second-model.md)만 줍니다. 속성은 재미로 붙인 것이라 순서나 세기를 뜻하지 않으며, `jobs.json`에서 바꿀 수 있습니다.

이 저장소를 만들 때, 옛 5단계 기록으로 다음 관문이 열리는 결함을 쓴 쪽과 앞선 확인이 놓쳤고, 이 저장소를 처음 본 다른 회사의 모델이 찾았습니다. 한 번 있었던 일이며, 늘 그렇다는 뜻은 아닙니다.

### 소환수

앱이나 봇도 판정을 도울 수 있습니다. 마법사는 터미널에서 파일을 직접 읽고, 소환수에게는 자료를 글로 건네고 답을 받아 옵니다. 하는 방법이 다를 뿐, 누가 더 낫다는 뜻은 아닙니다. 같은 회사가 둘 다일 수도 있습니다.

| Muse 앱 | Grok Bot | Gemini 앱 | dots |
|---|---|---|---|
| [공식 쪽](https://ai.meta.com/muse/) | [공식 쪽](https://x.ai/bot) | [공식 쪽](https://gemini.google.com/app/download) | [공식 쪽](https://chatgpt.com/dots/) |

AI에게 "소환수를 불러 줘"라고 말하면 됩니다. 처음 보내기 전에 AI가 어떤 자료를 어느 회사로 보내는지 말하고 허락을 받습니다. AI가 부를 수 없으면 사용자가 붙여 넣습니다. 자세한 순서는 [판정을 맡기는 방법](references/asking-an-app.md)에 있습니다.

**주의:** 소환수에게 보낸 자료는 그 회사로 나갑니다. 남에게 보이면 안 되는 자료는 넣지 않습니다.

다른 앱이나 봇은 `jobs.json`에 한 줄을 더하면 됩니다.

각 이름은 해당 회사의 상표이며, 이 저장소는 그 회사들과 제휴하거나 추천을 받은 것이 아닙니다.

## 파일과 한계

- `scripts/temper.py`는 단계별 통과 조건, 집계, 지문, 봉인된 복사본, 실행 기록을 관리합니다.
- `scripts/skill_tree.py`는 설치된 스킬을 읽고 스킬 트리를 보여 줍니다.
- `references/`에는 기준, 사례 모음, 측정, 다음 도구에 넘기는 절차가 있습니다.
- `examples/meeting-todos/`는 회의 기록에서 할 일을 뽑는 예제입니다.
- 사례가 적으면 점수가 흔들리기 쉽습니다. 모델의 답은 실행마다 달라질 수 있습니다. 점수는 어떤 사례를 골랐는지에 따라 달라집니다.
- 버그 하나를 고치거나 한 번만 할 일이라면 바로 처리합니다.

## 관련 도구

스킬을 시험하는 좋은 도구가 이미 여럿 있습니다. 아래는 2026-12-29에 각 도구의 공개 문서를 읽고 적은 것이며, 직접 돌려 보지는 않았습니다.

| 도구 | 잘하는 일 | 이 도구와 다른 점 |
|---|---|---|
| [skill-creator](https://github.com/anthropics/skills/tree/main/skills/skill-creator) (Anthropic) | 스킬 작성, 스킬이 있을 때와 없을 때(또는 옛 판)의 비교 실행, 결과 화면, 설명글 다듬기 | 이 도구는 스킬을 대신 써 주거나 불리는 때를 다듬지 않습니다. 고정한 사례 모음 하나, 덧붙이기만 하는 점수 파일, 글로 적은 멈춤 조건을 지킵니다 |
| [SkillCI](https://github.com/kabirnarang39/skillci) | CI에서 여러 모델로 전에 되던 것이 깨졌는지 보는 검사, 실패를 새 사례로 바꾸기, 보안 검사 | 이 도구에는 CI 연결, 여러 모델 비교, 보안 검사가 없습니다 |
| [Caliper](https://github.com/edonadei/caliper), [agent-skill-eval](https://pypi.org/project/agent-skill-eval/) | 실제 에이전트를 스킬이 있을 때와 없을 때 여러 번 돌려 성공, 토큰, 시간을 비교 | 이 도구는 에이전트를 돌리지 않습니다. 세션은 사용자나 에이전트가 엽니다 |
| [skillgrade](https://github.com/mgechev/skillgrade) | Docker 안에서 되풀이 시험, 스크립트·모델·사람을 통한 채점 | 이 도구에는 격리 실행과 되풀이 시험 통계가 없습니다 |
| [promptfoo](https://www.promptfoo.dev/docs/guides/test-agent-skills/) | 같은 과제를 스킬의 두 판에 나란히 돌리기 | 이 도구는 훨씬 작고 웹 화면이 없습니다 |

스킬을 자동으로 고쳐 주는 도구를 원한다면 다음을 먼저 살펴보는 것이 좋습니다. [SkillOpt](https://github.com/microsoft/SkillOpt), [darwin-skill](https://github.com/alchaincyf/darwin-skill), [hermes-agent-self-evolution](https://github.com/NousResearch/hermes-agent-self-evolution)은 고칠 내용을 제안하고 시험해서 더 나은 판을 남깁니다. 문서만 읽었고 직접 돌려 보지는 않았습니다. 이 저장소는 자동으로 고치지 않으며, 고치는 일은 사용자나 에이전트가 합니다. 고정한 사례 모음과 따로 둔 자료로 하는 확인은 이런 도구에도 흔하고, hermes 문서에는 알려진 틀린 답을 채점기에 넣어 보는 방법도 있습니다.

이 저장소가 더하는 것은 주로 절차입니다. 일하는 순서, 확인하는 쪽을 시험하는 일부러 만든 틀린 답, 단계마다 있는 관문, 멈추는 때의 규칙입니다. 자동 실행이나 통계가 필요하면 위 도구를 사용합니다. 같은 봉인된 사례 모음으로 실행했다면 항목별 판정을 결과 JSON 파일에 넣고 `temper add`로 기록합니다.

## 라이선스

MIT 라이선스입니다. [LICENSE](LICENSE)를 참고합니다.
