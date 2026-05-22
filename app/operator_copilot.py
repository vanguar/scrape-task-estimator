from __future__ import annotations

from copy import deepcopy

from app.copilot_schemas import (
    CopilotFinding,
    CopilotResponse,
    CopilotSuggestedPayload,
)


LONG_TEXT_FIELDS = {
    "description",
    "content",
    "body",
    "text",
    "details",
    "specifications",
    "specs",
    "bio",
    "about",
    "full_description",
}


TRANSLATIONS = {
    "en": {
        "summary_success_budget": (
            "Run produced usable output for {task_type}: "
            "{output_records} record(s) with final runtime {runtime}. "
            "The result looks valid, but coverage was capped by runtime budgets. "
            "Recommended next step: {action_text}."
        ),
        "summary_success_good": (
            "Run looks healthy for {task_type}: "
            "{output_records} record(s) survived cleaning on {runtime}. "
            "No major blocking signal is visible. Recommended next step: {action_text}."
        ),
        "summary_success_mixed": (
            "Run produced output for {task_type}, but quality is mixed: "
            "{output_records} cleaned record(s), average completeness {avg_completeness}, "
            "final runtime {runtime}. Recommended next step: {action_text}."
        ),
        "summary_failure_primary": (
            "Run did not produce a clean useful result for {task_type}. "
            "Leading issue: {lead}. Recommended next step: {action_text}."
        ),
        "summary_failure_generic": (
            "Run ended without a strong success signal for {task_type}. "
            "Recommended next step: {action_text}."
        ),
        "finding_timeout_title": "Run aborted or timed out",
        "finding_timeout_explanation": (
            "The run stopped before completion because the pipeline reported a timeout or abort condition. "
            "Stage: {timed_out_stage}. Reason: {abort_reason}."
        ),
        "finding_zero_output_title": "Zero output after cleaning",
        "finding_zero_output_explanation": (
            "The pipeline finished without usable cleaned records. "
            "Runner status: {runner_status}. Cleaner status: {cleaner_status}."
        ),
        "finding_budget_title": "Run was capped by runtime budgets",
        "finding_budget_explanation": (
            "The run hit one or more runtime safety budgets. "
            "The result may still be usable, but coverage is probably incomplete."
        ),
        "finding_adaptive_title": "Adaptive runtime switch was used",
        "finding_adaptive_explanation": (
            "The pipeline had to correct its execution path before finishing. "
            "Final strategy: {chosen_strategy}. Final runtime: {chosen_runtime}."
        ),
        "finding_api_title": "API path is available and likely preferred",
        "finding_api_explanation": (
            "The run exposed a viable API-oriented path. "
            "That usually makes API-first retries safer and more stable than forcing HTML or browser extraction."
        ),
        "finding_quality_title": "Quality gate rejected or weakened part of the dataset",
        "finding_quality_explanation": (
            "The quality gate downgraded part of the dataset. "
            "Low-completeness rejects: {rejected_low}. "
            "Bad-description rejects: {rejected_bad_desc}. "
            "Weak descriptions: {weak_desc}. "
            "Average completeness: {avg_completeness}."
        ),
        "finding_recovery_title": "Recovery artifacts are available",
        "finding_recovery_explanation": (
            "The run produced recovery artifacts that can help explain the failure pattern "
            "or guide a safer retry."
        ),
        "finding_mixed_title": "Run completed with mixed signals",
        "finding_mixed_explanation": (
            "The run finished without a single dominant failure pattern, "
            "but the remaining signals still deserve operator review."
        ),
        "finding_history_title": "Recent history shows the same pattern",
        "finding_history_explanation": (
            "Recent runs suggest this is not a one-off issue. "
            "Pattern: {pattern}. Matching recent runs: {count}."
        ),
        "note_history_pattern": (
            "Recent history suggests a repeated pattern: {pattern} ({count} matching run(s))."
        ),
        "note_api_retry": "API-oriented retry is likely safer than forcing HTML/browser fallback.",
        "note_budget_cap": "This looks more like a coverage cap than a hard extraction failure.",
        "note_trim_longtext": "Long-text fields are the first candidates to trim for a safer retry.",
        "note_recovery": "Recovery artifacts exist and should be reviewed before aggressive retries.",
        "note_final_strategy_runtime": (
            "Final execution path: {strategy}. Final runtime: {runtime}."
        ),
        "note_final_strategy_only": "Final execution path: {strategy}.",
        "note_final_runtime_only": "Final runtime: {runtime}.",
        "payload_hint_same_as_input": (
            "Keep the payload close to the original request. No retry shaping is needed yet."
        ),
        "payload_hint_safer_retry": (
            "Use a smaller and safer retry first, then expand again if the signal improves."
        ),
        "action_inspect_timeout_and_retry_with_quick_or_narrower_scope": (
            "inspect timeout details, then retry with quick scope or a narrower payload"
        ),
        "action_inspect_recovery_artifacts_then_retry": (
            "inspect recovery artifacts first, then retry"
        ),
        "action_retry_after_narrowing_fields_or_reducing_scope": (
            "retry after narrowing fields or reducing scope"
        ),
        "action_result_is_valid_but_capped_consider_full_or_split_strategy": (
            "treat the result as valid but capped and consider a fuller or split strategy"
        ),
        "action_prefer_api_path_for_retry": (
            "prefer the API-oriented path for retry"
        ),
        "action_narrow_long_text_fields_or_review_detail_extraction": (
            "trim long-text fields or review detail-page extraction"
        ),
        "action_review_final_runtime_bias_and_retry_conservatively": (
            "review the final runtime bias and retry conservatively"
        ),
        "action_accept_result_and_continue": "accept the current result and continue",
        "finding_no_signal_title": "No strong extraction signal is visible",
        "finding_no_signal_explanation": (
            "The run looks under-specified for this site. "
            "Probe/build signals stayed weak, traversal remained in manual review, "
            "or extraction never found a stable listing entry point."
        ),
        "finding_browser_blocked_title": "Browser fallback is unavailable in the current environment",
        "finding_browser_blocked_explanation": (
            "The pipeline could not rely on browser fallback in the current environment. "
            "Repeating the same payload is unlikely to improve the result unless the environment "
            "or execution path changes."
        ),
        "note_no_signal": "This looks like a site-fit or weak-signal problem, not just a small retry miss.",
        "note_browser_blocked": "Browser fallback is unavailable in the current environment, so repeating the same path is unlikely to help.",
        "action_review_site_fit_or_runtime_constraints_before_retry": (
            "review site fit or runtime constraints before retrying"
        ),
        "finding_hard_domain_title": "This domain blocks HTTP scraping",
        "finding_hard_domain_explanation": (
            "The target domain is a known anti-bot domain. "
            "HTTP requests are intercepted by WAF or bot detection and return no real data. "
            "Recommendation: use browser + proxy rotation or the domain's official API."
        ),
        "note_hard_domain": (
            "HTTP will never work on this domain. "
            "Browser + proxy rotation or an official API are required."
        ),
        "action_use_browser_plus_proxy_or_official_api": (
            "set up browser + proxy rotation or use the domain's official API"
        ),
    },
    "uk": {
        "summary_success_budget": (
            "Запуск дав придатний результат для {task_type}: "
            "{output_records} запис(ів) із фінальним runtime {runtime}. "
            "Результат виглядає валідним, але покриття було обмежене runtime-бюджетами. "
            "Рекомендований наступний крок: {action_text}."
        ),
        "summary_success_good": (
            "Запуск виглядає здоровим для {task_type}: "
            "{output_records} запис(ів) пройшли очищення у режимі {runtime}. "
            "Сильних блокуючих сигналів не видно. Рекомендований наступний крок: {action_text}."
        ),
        "summary_success_mixed": (
            "Запуск дав результат для {task_type}, але якість змішана: "
            "{output_records} очищених запис(ів), середня повнота {avg_completeness}, "
            "фінальний runtime {runtime}. Рекомендований наступний крок: {action_text}."
        ),
        "summary_failure_primary": (
            "Запуск не дав чистого корисного результату для {task_type}. "
            "Головна проблема: {lead}. Рекомендований наступний крок: {action_text}."
        ),
        "summary_failure_generic": (
            "Запуск завершився без сильного сигналу успіху для {task_type}. "
            "Рекомендований наступний крок: {action_text}."
        ),
        "finding_timeout_title": "Запуск було аварійно зупинено або він уперся в таймаут",
        "finding_timeout_explanation": (
            "Запуск не дійшов до нормального завершення, бо pipeline повернув таймаут або аварійне зупинення. "
            "Етап: {timed_out_stage}. Причина: {abort_reason}."
        ),
        "finding_zero_output_title": "Після очищення немає вихідних записів",
        "finding_zero_output_explanation": (
            "Після завершення pipeline не залишилося жодного придатного очищеного запису. "
            "Статус runner: {runner_status}. Статус cleaner: {cleaner_status}."
        ),
        "finding_budget_title": "Запуск уперся в runtime-бюджети",
        "finding_budget_explanation": (
            "Запуск уперся в один або кілька runtime-лімітів безпеки. "
            "Результат усе ще може бути корисним, але покриття, ймовірно, неповне."
        ),
        "finding_adaptive_title": "Було використано адаптивне перемикання runtime",
        "finding_adaptive_explanation": (
            "Pipeline довелося скоригувати маршрут виконання перед завершенням. "
            "Фінальна стратегія: {chosen_strategy}. Фінальний runtime: {chosen_runtime}."
        ),
        "finding_api_title": "API-шлях доступний і, ймовірно, пріоритетний",
        "finding_api_explanation": (
            "Запуск показав робочий API-орієнтований шлях. "
            "Зазвичай це означає, що API-first retry буде стабільнішим, ніж примусовий HTML або browser extraction."
        ),
        "finding_quality_title": "Quality gate відхилив або послабив частину датасету",
        "finding_quality_explanation": (
            "Quality gate послабив частину датасету. "
            "Відхилено через неповноту: {rejected_low}. "
            "Відхилено через поганий опис: {rejected_bad_desc}. "
            "Слабкі описи: {weak_desc}. "
            "Середня повнота: {avg_completeness}."
        ),
        "finding_recovery_title": "Доступні recovery artifacts",
        "finding_recovery_explanation": (
            "Запуск зберіг recovery artifacts, які можуть допомогти зрозуміти failure pattern "
            "або підказати безпечніший retry."
        ),
        "finding_mixed_title": "Запуск завершився зі змішаними сигналами",
        "finding_mixed_explanation": (
            "Запуск завершився без одного домінуючого failure pattern, "
            "але сигнали, що залишилися, все одно варто переглянути оператору."
        ),
        "finding_history_title": "Недавня історія показує той самий патерн",
        "finding_history_explanation": (
            "Недавні запуски підказують, що це не разовий збій. "
            "Патерн: {pattern}. Кількість схожих недавніх запусків: {count}."
        ),
        "note_history_pattern": (
            "Недавня історія показує повторюваний патерн: {pattern} ({count} схожих запуск(ів))."
        ),
        "note_api_retry": "API-орієнтований retry, ймовірно, безпечніший, ніж примусовий HTML/browser fallback.",
        "note_budget_cap": "Це більше схоже на обмеження покриття, а не на жорсткий збій extraction.",
        "note_trim_longtext": "Long-text поля — перші кандидати на обрізання для безпечнішого retry.",
        "note_recovery": "Recovery artifacts уже є, їх варто переглянути перед агресивним retry.",
        "note_final_strategy_runtime": (
            "Підсумковий маршрут виконання: {strategy}. Підсумковий runtime: {runtime}."
        ),
        "note_final_strategy_only": "Підсумковий маршрут виконання: {strategy}.",
        "note_final_runtime_only": "Підсумковий runtime: {runtime}.",
        "payload_hint_same_as_input": (
            "Залиш payload максимально близьким до початкового запиту. Додаткове shaping поки не потрібне."
        ),
        "payload_hint_safer_retry": (
            "Спочатку зроби менший і безпечніший retry, а вже потім розширюй його, якщо сигнал покращиться."
        ),
        "action_inspect_timeout_and_retry_with_quick_or_narrower_scope": (
            "перевірити таймаут і потім повторити запуск із quick scope або вужчим payload"
        ),
        "action_inspect_recovery_artifacts_then_retry": (
            "спочатку переглянути recovery artifacts, а потім повторити запуск"
        ),
        "action_retry_after_narrowing_fields_or_reducing_scope": (
            "повторити запуск після звуження полів або зменшення scope"
        ),
        "action_result_is_valid_but_capped_consider_full_or_split_strategy": (
            "вважати результат валідним, але обмеженим бюджетами, і подумати про ширший або розбитий запуск"
        ),
        "action_prefer_api_path_for_retry": (
            "для retry віддати перевагу API-орієнтованому шляху"
        ),
        "action_narrow_long_text_fields_or_review_detail_extraction": (
            "прибрати long-text поля або переглянути detail-page extraction"
        ),
        "action_review_final_runtime_bias_and_retry_conservatively": (
            "переглянути фінальний runtime і повторювати запуск обережно"
        ),
        "action_accept_result_and_continue": "прийняти поточний результат і рухатися далі",
        "finding_no_signal_title": "Сильного extraction-сигналу не видно",
        "finding_no_signal_explanation": (
            "Для цього сайту запуск виглядає недовизначеним. "
            "Probe/build сигнали лишилися слабкими, traversal залишився в manual review, "
            "або extraction не знайшов стабільну точку входу для listing."
        ),
        "finding_browser_blocked_title": "Browser fallback недоступний у поточному середовищі",
        "finding_browser_blocked_explanation": (
            "Pipeline не зміг спертися на browser fallback у поточному середовищі. "
            "Повторення того самого payload навряд чи покращить результат, "
            "поки не зміниться середовище або маршрут виконання."
        ),
        "note_no_signal": "Це більше схоже на проблему site-fit або слабких сигналів, а не на дрібний промах retry.",
        "note_browser_blocked": "Browser fallback недоступний у поточному середовищі, тому повторення того самого шляху навряд чи допоможе.",
        "action_review_site_fit_or_runtime_constraints_before_retry": (
            "спочатку перевірити site-fit або runtime-обмеження, а вже потім повторювати запуск"
        ),
        "finding_hard_domain_title": "Цей домен блокує HTTP-scraping",
        "finding_hard_domain_explanation": (
            "Цільовий домен визнано відомим антибот-доменом. "
            "HTTP-запити перехоплюються WAF або bot detection і не повертають реальних даних. "
            "Рекомендація: використовувати browser + ротацію проксі або офіційний API домену."
        ),
        "note_hard_domain": (
            "HTTP на цьому домені ніколи не спрацює. "
            "Потрібні browser + проксі або офіційний API."
        ),
        "action_use_browser_plus_proxy_or_official_api": (
            "налаштувати browser + ротацію проксі або використовувати офіційний API домену"
        ),
    },
    "de": {
        "summary_success_budget": (
            "Der Lauf hat ein brauchbares Ergebnis für {task_type} geliefert: "
            "{output_records} Datensatz/Datensätze mit finaler Runtime {runtime}. "
            "Das Ergebnis wirkt valide, aber die Abdeckung wurde durch Runtime-Budgets begrenzt. "
            "Empfohlener nächster Schritt: {action_text}."
        ),
        "summary_success_good": (
            "Der Lauf wirkt gesund für {task_type}: "
            "{output_records} Datensatz/Datensätze haben das Cleaning in Runtime {runtime} überstanden. "
            "Es ist kein starkes blockierendes Signal sichtbar. Empfohlener nächster Schritt: {action_text}."
        ),
        "summary_success_mixed": (
            "Der Lauf hat für {task_type} ein Ergebnis geliefert, aber die Qualität ist gemischt: "
            "{output_records} bereinigte Datensatz/Datensätze, durchschnittliche Vollständigkeit {avg_completeness}, "
            "finale Runtime {runtime}. Empfohlener nächster Schritt: {action_text}."
        ),
        "summary_failure_primary": (
            "Der Lauf hat kein sauberes, nützliches Ergebnis für {task_type} geliefert. "
            "Hauptproblem: {lead}. Empfohlener nächster Schritt: {action_text}."
        ),
        "summary_failure_generic": (
            "Der Lauf endete ohne starkes Erfolgssignal für {task_type}. "
            "Empfohlener nächster Schritt: {action_text}."
        ),
        "finding_timeout_title": "Lauf wurde abgebrochen oder lief in ein Timeout",
        "finding_timeout_explanation": (
            "Der Lauf wurde nicht regulär abgeschlossen, weil die Pipeline ein Timeout "
            "oder einen Abbruch gemeldet hat. Stufe: {timed_out_stage}. Grund: {abort_reason}."
        ),
        "finding_zero_output_title": "Nach dem Cleaning gibt es keine Ausgabedatensätze",
        "finding_zero_output_explanation": (
            "Nach Abschluss der Pipeline blieben keine brauchbaren bereinigten Datensätze übrig. "
            "Runner-Status: {runner_status}. Cleaner-Status: {cleaner_status}."
        ),
        "finding_budget_title": "Der Lauf wurde durch Runtime-Budgets begrenzt",
        "finding_budget_explanation": (
            "Der Lauf hat ein oder mehrere Runtime-Sicherheitsbudgets erreicht. "
            "Das Ergebnis kann weiterhin brauchbar sein, aber die Abdeckung ist wahrscheinlich unvollständig."
        ),
        "finding_adaptive_title": "Ein adaptiver Runtime-Wechsel wurde verwendet",
        "finding_adaptive_explanation": (
            "Die Pipeline musste ihren Ausführungspfad vor dem Abschluss korrigieren. "
            "Finale Strategie: {chosen_strategy}. Finale Runtime: {chosen_runtime}."
        ),
        "finding_api_title": "Ein API-Pfad ist verfügbar und wahrscheinlich zu bevorzugen",
        "finding_api_explanation": (
            "Der Lauf hat einen tragfähigen API-orientierten Pfad gezeigt. "
            "Dadurch sind API-first-Retries meist stabiler als erzwungene HTML- oder Browser-Extraktion."
        ),
        "finding_quality_title": "Das Quality Gate hat Teile des Datensatzes verworfen oder abgeschwächt",
        "finding_quality_explanation": (
            "Das Quality Gate hat Teile des Datensatzes abgeschwächt. "
            "Verworfen wegen geringer Vollständigkeit: {rejected_low}. "
            "Verworfen wegen schlechter Beschreibung: {rejected_bad_desc}. "
            "Schwache Beschreibungen: {weak_desc}. "
            "Durchschnittliche Vollständigkeit: {avg_completeness}."
        ),
        "finding_recovery_title": "Recovery-Artefakte sind verfügbar",
        "finding_recovery_explanation": (
            "Der Lauf hat Recovery-Artefakte erzeugt, die beim Verständnis des Fehlermusters "
            "oder bei einem sichereren Retry helfen können."
        ),
        "finding_mixed_title": "Der Lauf endete mit gemischten Signalen",
        "finding_mixed_explanation": (
            "Der Lauf endete ohne ein einzelnes dominantes Fehlermuster, "
            "aber die verbleibenden Signale sollten dennoch vom Operator geprüft werden."
        ),
        "finding_history_title": "Die jüngere Historie zeigt dasselbe Muster",
        "finding_history_explanation": (
            "Jüngere Läufe deuten darauf hin, dass dies kein einmaliger Fehler ist. "
            "Muster: {pattern}. Passende jüngere Läufe: {count}."
        ),
        "note_history_pattern": (
            "Die jüngere Historie deutet auf ein wiederkehrendes Muster hin: {pattern} ({count} passende Lauf/Läufe)."
        ),
        "note_api_retry": "Ein API-orientierter Retry ist wahrscheinlich sicherer als ein erzwungener HTML-/Browser-Fallback.",
        "note_budget_cap": "Das wirkt eher wie eine Abdeckungsgrenze als wie ein harter Extraktionsfehler.",
        "note_trim_longtext": "Long-Text-Felder sind die ersten Kandidaten, die man für einen sichereren Retry kürzen sollte.",
        "note_recovery": "Recovery-Artefakte sind vorhanden und sollten vor aggressiven Retries geprüft werden.",
        "note_final_strategy_runtime": (
            "Finaler Ausführungspfad: {strategy}. Finale Runtime: {runtime}."
        ),
        "note_final_strategy_only": "Finaler Ausführungspfad: {strategy}.",
        "note_final_runtime_only": "Finale Runtime: {runtime}.",
        "payload_hint_same_as_input": (
            "Den Payload nah an der ursprünglichen Anfrage lassen. Zusätzliche Retry-Formung ist noch nicht nötig."
        ),
        "payload_hint_safer_retry": (
            "Zuerst einen kleineren und sichereren Retry verwenden und erst danach wieder erweitern, falls das Signal besser wird."
        ),
        "action_inspect_timeout_and_retry_with_quick_or_narrower_scope": (
            "Timeout prüfen und dann mit Quick-Scope oder engerem Payload erneut starten"
        ),
        "action_inspect_recovery_artifacts_then_retry": (
            "zuerst Recovery-Artefakte prüfen und dann erneut starten"
        ),
        "action_retry_after_narrowing_fields_or_reducing_scope": (
            "nach engerer Feldauswahl oder kleinerem Scope erneut starten"
        ),
        "action_result_is_valid_but_capped_consider_full_or_split_strategy": (
            "das Ergebnis als valide, aber budgetbegrenzt behandeln und eine breitere oder aufgeteilte Strategie erwägen"
        ),
        "action_prefer_api_path_for_retry": (
            "für den Retry den API-orientierten Pfad bevorzugen"
        ),
        "action_narrow_long_text_fields_or_review_detail_extraction": (
            "Long-Text-Felder reduzieren oder die Detail-Extraktion prüfen"
        ),
        "action_review_final_runtime_bias_and_retry_conservatively": (
            "die finale Runtime-Tendenz prüfen und konservativ erneut starten"
        ),
        "action_accept_result_and_continue": "das aktuelle Ergebnis akzeptieren und fortfahren",
        "finding_no_signal_title": "Es ist kein starkes Extraktionssignal sichtbar",
        "finding_no_signal_explanation": (
            "Für diese Seite wirkt der Lauf zu schwach spezifiziert. "
            "Probe-/Build-Signale blieben schwach, Traversal blieb im Manual-Review-Modus, "
            "oder die Extraktion fand keinen stabilen Listing-Einstiegspunkt."
        ),
        "finding_browser_blocked_title": "Browser-Fallback ist in der aktuellen Umgebung nicht verfügbar",
        "finding_browser_blocked_explanation": (
            "Die Pipeline konnte sich in der aktuellen Umgebung nicht auf den Browser-Fallback stützen. "
            "Ein Retry mit demselben Payload verbessert das Ergebnis wahrscheinlich nicht, "
            "solange sich Umgebung oder Ausführungspfad nicht ändern."
        ),
        "note_no_signal": "Das sieht eher nach einem Site-Fit-/Schwachsignal-Problem aus als nach einem kleinen Retry-Fehlschlag.",
        "note_browser_blocked": "Browser-Fallback ist in der aktuellen Umgebung nicht verfügbar, daher hilft ein Retry auf demselben Pfad wahrscheinlich nicht.",
        "action_review_site_fit_or_runtime_constraints_before_retry": (
            "zuerst Site-Fit oder Runtime-Beschränkungen prüfen und erst dann erneut starten"
        ),
        "finding_hard_domain_title": "Diese Domain blockiert HTTP-Scraping grundsätzlich",
        "finding_hard_domain_explanation": (
            "Die Ziel-Domain ist als bekannte Anti-Bot-Domain eingestuft. "
            "HTTP-Anfragen werden von WAF oder Bot-Detection abgefangen und liefern keine echten Daten. "
            "Empfehlung: Browser + Proxy-Rotation oder die offizielle API der Domain verwenden."
        ),
        "note_hard_domain": (
            "HTTP wird auf dieser Domain niemals funktionieren. "
            "Browser + Proxy-Rotation oder eine offizielle API sind zwingend erforderlich."
        ),
        "action_use_browser_plus_proxy_or_official_api": (
            "Browser + Proxy-Rotation einrichten oder die offizielle API der Domain verwenden"
        ),
    },
    "ru": {
        "finding_hard_domain_title": "Этот домен блокирует HTTP-scraping",
        "finding_hard_domain_explanation": (
            "Целевой домен признан известным антибот-доменом. "
            "HTTP-запросы перехватываются WAF или bot-detection и не возвращают реальных данных. "
            "Рекомендация: использовать browser + ротацию прокси или официальный API домена."
        ),
        "note_hard_domain": (
            "HTTP на этом домене работать не будет никогда. "
            "Нужны browser + прокси или официальный API."
        ),
        "action_use_browser_plus_proxy_or_official_api": (
            "настроить browser + ротацию прокси или использовать официальный API домена"
        ),
    },
}


class OperatorCopilot:
    """
    Pre-LLM deterministic operator copilot with multilingual output.
    """

    def analyze_post_run(
        self,
        request_data: dict,
        pipeline_result: dict,
        lang: str = "en",
        history_context: list[dict] | None = None,
    ) -> CopilotResponse:
        safe_request = deepcopy(request_data or {})
        safe_result = deepcopy(pipeline_result or {})
        safe_lang = self._lang(lang)
        safe_history = self._normalize_history_context(history_context)

        findings = self._extract_top_findings(
            safe_request,
            safe_result,
            safe_lang,
            safe_history,
        )
        recommended_action = self._recommend_action(safe_request, safe_result, findings)
        suggested_payload = self._build_suggested_retry_payload(
            safe_request,
            safe_result,
            recommended_action,
            safe_lang,
        )
        summary = self._build_summary(
            safe_request,
            safe_result,
            findings,
            recommended_action,
            safe_lang,
        )
        ui_focus = self._pick_ui_focus(safe_result, findings, recommended_action)
        operator_notes = self._build_operator_notes(
            safe_result,
            recommended_action,
            safe_lang,
            safe_history,
        )

        return CopilotResponse(
            summary=summary,
            top_findings=findings,
            recommended_action=recommended_action,
            suggested_retry_payload=suggested_payload,
            suggested_ui_focus=ui_focus,
            operator_notes=operator_notes,
        )

    def _lang(self, lang: str | None) -> str:
        normalized = str(lang or "en").strip().lower()
        if normalized in {"en", "uk", "de", "ru"}:
            return normalized
        return "en"

    def _msg(self, lang: str, key: str, **kwargs) -> str:
        template = TRANSLATIONS[self._lang(lang)].get(key) or TRANSLATIONS["en"][key]
        return template.format(**kwargs)

    def _action_text(self, lang: str, action: str) -> str:
        key = f"action_{action}"
        if key in TRANSLATIONS[self._lang(lang)]:
            return self._msg(lang, key)
        return action.replace("_", " ")

    def _humanize_identifier(self, value: str) -> str:
        raw = str(value or "").strip()
        if not raw:
            return "unknown"

        parts = [part for part in raw.replace("-", "_").split("_") if part]
        acronyms = {
            "api": "API",
            "html": "HTML",
            "http": "HTTP",
            "https": "HTTPS",
            "json": "JSON",
            "xhr": "XHR",
            "js": "JS",
            "ui": "UI",
            "llm": "LLM",
            "spa": "SPA",
        }

        human_parts: list[str] = []
        for part in parts:
            lowered = part.lower()
            if lowered in acronyms:
                human_parts.append(acronyms[lowered])
            elif part.isupper():
                human_parts.append(part)
            else:
                human_parts.append(lowered)

        return " ".join(human_parts)

    def _humanize_task_type(self, task_type: str) -> str:
        return self._humanize_identifier(task_type)

    def _humanize_runtime(self, runtime: str, lang: str) -> str:
        normalized = str(runtime or "").strip().lower()
        labels = {
            "en": {
                "http": "HTTP",
                "api": "API",
                "browser": "browser",
                "hybrid": "hybrid",
                "unknown": "unknown",
            },
            "uk": {
                "http": "HTTP",
                "api": "API",
                "browser": "браузер",
                "hybrid": "гібридний режим",
                "unknown": "невідомий режим",
            },
            "de": {
                "http": "HTTP",
                "api": "API",
                "browser": "Browser",
                "hybrid": "Hybrid-Modus",
                "unknown": "unbekannte Runtime",
            },
            "ru": {
                "http": "HTTP",
                "api": "API",
                "browser": "браузер",
                "hybrid": "гибридный режим",
                "unknown": "неизвестный режим",
            },
        }
        lang_key = self._lang(lang)
        if normalized in labels[lang_key]:
            return labels[lang_key][normalized]
        return self._humanize_identifier(runtime)

    def _humanize_strategy(self, strategy: str, lang: str) -> str:
        normalized = str(strategy or "").strip().lower()
        labels = {
            "en": {
                "html_trial": "HTML path",
                "api_trial": "API path",
                "browser_trial": "browser path",
                "embedded_json_trial": "embedded JSON path",
                "adaptive_switch": "adaptive runtime switch",
                "unknown": "unknown strategy",
            },
            "uk": {
                "html_trial": "HTML-маршрут",
                "api_trial": "API-маршрут",
                "browser_trial": "browser-маршрут",
                "embedded_json_trial": "маршрут через embedded JSON",
                "adaptive_switch": "адаптивне перемикання runtime",
                "unknown": "невідома стратегія",
            },
            "de": {
                "html_trial": "HTML-Pfad",
                "api_trial": "API-Pfad",
                "browser_trial": "Browser-Pfad",
                "embedded_json_trial": "Embedded-JSON-Pfad",
                "adaptive_switch": "adaptiver Runtime-Wechsel",
                "unknown": "unbekannte Strategie",
            },
            "ru": {
                "html_trial": "HTML-маршрут",
                "api_trial": "API-маршрут",
                "browser_trial": "браузер-маршрут",
                "embedded_json_trial": "маршрут через embedded JSON",
                "adaptive_switch": "адаптивное переключение runtime",
                "unknown": "неизвестная стратегия",
            },
        }
        lang_key = self._lang(lang)

        if not normalized:
            return labels[lang_key]["unknown"]

        if "adaptive_switch" in normalized:
            return labels[lang_key]["adaptive_switch"]
        if "embedded_json" in normalized:
            return labels[lang_key]["embedded_json_trial"]
        if "browser" in normalized:
            return labels[lang_key]["browser_trial"]
        if "api" in normalized and "trial" in normalized:
            return labels[lang_key]["api_trial"]
        if "html" in normalized:
            return labels[lang_key]["html_trial"]

        return self._humanize_identifier(strategy)
    
    def _normalize_history_context(self, history_context: list[dict] | None) -> list[dict]:
        normalized: list[dict] = []

        for item in history_context or []:
            if isinstance(item, dict):
                normalized.append(deepcopy(item))

        return normalized[:10]


    def _history_pattern_label(self, pattern_key: str, lang: str) -> str:
        labels = {
            "en": {
                "timeout": "timeout or abort",
                "budget": "budget cap",
                "api": "API-oriented path",
                "zero_output": "zero output after cleaning",
            },
            "uk": {
                "timeout": "таймаут або аварійне зупинення",
                "budget": "обмеження через бюджети",
                "api": "API-орієнтований шлях",
                "zero_output": "нульовий результат після очищення",
            },
            "de": {
                "timeout": "Timeout oder Abbruch",
                "budget": "Budget-Begrenzung",
                "api": "API-orientierter Pfad",
                "zero_output": "keine Datensätze nach dem Cleaning",
            },
        }

        lang_key = self._lang(lang)
        return labels[lang_key].get(pattern_key, pattern_key)


    def _build_history_signal(
        self,
        pipeline_result: dict,
        history_context: list[dict],
        lang: str,
    ) -> dict | None:
        if not history_context:
            return None

        timeout_count = 0
        budget_count = 0
        api_count = 0
        zero_output_count = 0

        for item in history_context:
            item_abort_reason = str(item.get("abort_reason") or "").strip()
            item_timed_out_stage = str(item.get("timed_out_stage") or "").strip()
            item_quality = item.get("quality_report") or {}
            item_output_records = int(item_quality.get("output_records") or 0)

            if item_abort_reason or item_timed_out_stage:
                timeout_count += 1

            if self._has_budget_hit(item):
                budget_count += 1

            if self._has_api_plan(item) and self._has_api_promotion_note(item):
                api_count += 1

            if item_output_records == 0:
                zero_output_count += 1

        current_quality = pipeline_result.get("quality_report") or {}
        current_output_records = int(current_quality.get("output_records") or 0)

        current_timeout = bool(
            str(pipeline_result.get("abort_reason") or "").strip()
            or str(pipeline_result.get("timed_out_stage") or "").strip()
        )
        current_budget = self._has_budget_hit(pipeline_result)
        current_api = self._has_api_plan(pipeline_result) and self._has_api_promotion_note(pipeline_result)
        current_zero_output = current_output_records == 0

        pattern_key = None
        count = 0
        severity = "warning"

        if current_timeout and timeout_count >= 2:
            pattern_key = "timeout"
            count = timeout_count
        elif current_budget and budget_count >= 2:
            pattern_key = "budget"
            count = budget_count
        elif current_zero_output and zero_output_count >= 2:
            pattern_key = "zero_output"
            count = zero_output_count
        elif current_api and api_count >= 2:
            pattern_key = "api"
            count = api_count
            severity = "info"

        if not pattern_key:
            return None

        pattern_label = self._history_pattern_label(pattern_key, lang)

        return {
            "severity": severity,
            "pattern_key": pattern_key,
            "pattern_label": pattern_label,
            "count": count,
            "evidence": [
                f"history_pattern={pattern_key}",
                f"matching_recent_runs={count}",
            ],
        }

    def _build_summary(
        self,
        request_data: dict,
        pipeline_result: dict,
        findings: list[CopilotFinding],
        recommended_action: str,
        lang: str,
    ) -> str:
        runner_status = str(pipeline_result.get("runner_status") or "unknown").strip()
        cleaner_status = str(pipeline_result.get("cleaner_status") or "unknown").strip()

        raw_task_type = str(pipeline_result.get("task_type") or "unknown").strip()
        task_type = self._humanize_task_type(raw_task_type)

        quality = pipeline_result.get("quality_report") or {}
        output_records = int(quality.get("output_records") or 0)
        avg_completeness = float(quality.get("average_record_completeness") or 0.0)

        strategy = pipeline_result.get("strategy_decision") or {}
        runtime = str(
            pipeline_result.get("final_runtime_mode")
            or strategy.get("chosen_runtime_mode")
            or "unknown"
        ).strip()
        runtime_human = self._humanize_runtime(runtime, lang)

        action_text = self._action_text(lang, recommended_action)

        if output_records > 0 and runner_status in {"ok", "partial"} and cleaner_status in {"ok", "partial"}:
            if self._has_budget_hit(pipeline_result):
                return self._msg(
                    lang,
                    "summary_success_budget",
                    task_type=task_type,
                    output_records=output_records,
                    runtime=runtime_human,
                    action_text=action_text,
                )

            if avg_completeness >= 0.65:
                return self._msg(
                    lang,
                    "summary_success_good",
                    task_type=task_type,
                    output_records=output_records,
                    runtime=runtime_human,
                    action_text=action_text,
                )

            return self._msg(
                lang,
                "summary_success_mixed",
                task_type=task_type,
                output_records=output_records,
                avg_completeness=f"{avg_completeness:.2f}",
                runtime=runtime_human,
                action_text=action_text,
            )

        if findings:
            lead = findings[0].title
            return self._msg(
                lang,
                "summary_failure_primary",
                task_type=task_type,
                lead=lead,
                action_text=action_text,
            )

        return self._msg(
            lang,
            "summary_failure_generic",
            task_type=task_type,
            action_text=action_text,
        )

    def _extract_top_findings(
        self,
        request_data: dict,
        pipeline_result: dict,
        lang: str,
        history_context: list[dict] | None = None,
    ) -> list[CopilotFinding]:
        findings: list[CopilotFinding] = []

        quality = pipeline_result.get("quality_report") or {}
        output_records = int(quality.get("output_records") or 0)
        avg_completeness = float(quality.get("average_record_completeness") or 0.0)
        rejected_low = int(quality.get("rejected_low_completeness_records") or 0)
        rejected_bad_desc = int(quality.get("rejected_bad_description_records") or 0)
        weak_desc = int(quality.get("weak_description_records") or 0)

        runner_status = str(pipeline_result.get("runner_status") or "unknown").strip()
        cleaner_status = str(pipeline_result.get("cleaner_status") or "unknown").strip()

        errors = [str(x) for x in (pipeline_result.get("errors") or []) if str(x).strip()]
        warnings = [str(x) for x in (pipeline_result.get("warnings") or []) if str(x).strip()]
        diagnostics = [str(x) for x in (pipeline_result.get("diagnostics_notes") or []) if str(x).strip()]
        recovery_artifacts = pipeline_result.get("recovery_artifacts") or []

        abort_reason = str(pipeline_result.get("abort_reason") or "").strip()
        timed_out_stage = str(pipeline_result.get("timed_out_stage") or "").strip()
        has_api_plan = bool(pipeline_result.get("has_api_plan"))

        strategy = pipeline_result.get("strategy_decision") or {}
        raw_chosen_runtime = str(strategy.get("chosen_runtime_mode") or "").strip() or "unknown"
        raw_chosen_strategy = str(strategy.get("chosen_strategy") or "").strip() or "unknown"

        chosen_runtime = self._humanize_runtime(raw_chosen_runtime, lang)
        chosen_strategy = self._humanize_strategy(raw_chosen_strategy, lang)

        if abort_reason or timed_out_stage:
            findings.append(
                CopilotFinding(
                    title=self._msg(lang, "finding_timeout_title"),
                    severity="error",
                    explanation=self._msg(
                        lang,
                        "finding_timeout_explanation",
                        abort_reason=abort_reason or "none",
                        timed_out_stage=timed_out_stage or "none",
                    ),
                    evidence=[
                        abort_reason or "no abort_reason",
                        timed_out_stage or "no timed_out_stage",
                    ],
                )
            )

        if output_records == 0:
            findings.append(
                CopilotFinding(
                    title=self._msg(lang, "finding_zero_output_title"),
                    severity="error",
                    explanation=self._msg(
                        lang,
                        "finding_zero_output_explanation",
                        runner_status=runner_status,
                        cleaner_status=cleaner_status,
                    ),
                    evidence=[
                        f"output_records={output_records}",
                        f"runner_status={runner_status}",
                        f"cleaner_status={cleaner_status}",
                    ],
                )
            )

        if self._has_browser_runtime_block(pipeline_result):
            findings.append(
                CopilotFinding(
                    title=self._msg(lang, "finding_browser_blocked_title"),
                    severity="warning" if output_records == 0 else "info",
                    explanation=self._msg(lang, "finding_browser_blocked_explanation"),
                    evidence=self._extract_browser_block_notes(pipeline_result),
                )
            )

        if output_records == 0 and self._looks_like_no_signal_site(pipeline_result):
            findings.append(
                CopilotFinding(
                    title=self._msg(lang, "finding_no_signal_title"),
                    severity="warning",
                    explanation=self._msg(lang, "finding_no_signal_explanation"),
                    evidence=self._extract_no_signal_evidence(pipeline_result),
                )
            )

        if output_records == 0 and self._looks_like_hard_domain_block(pipeline_result):
            findings.append(
                CopilotFinding(
                    title=self._msg(lang, "finding_hard_domain_title"),
                    severity="error",
                    explanation=self._msg(lang, "finding_hard_domain_explanation"),
                    evidence=self._extract_hard_domain_notes(pipeline_result),
                )
            )

        if self._has_budget_hit(pipeline_result):
            findings.append(
                CopilotFinding(
                    title=self._msg(lang, "finding_budget_title"),
                    severity="warning",
                    explanation=self._msg(lang, "finding_budget_explanation"),
                    evidence=self._extract_budget_notes(pipeline_result),
                )
            )

        if raw_chosen_strategy and "adaptive_switch" in raw_chosen_strategy:
            findings.append(
                CopilotFinding(
                    title=self._msg(lang, "finding_adaptive_title"),
                    severity="warning",
                    explanation=self._msg(
                        lang,
                        "finding_adaptive_explanation",
                        chosen_strategy=chosen_strategy,
                        chosen_runtime=chosen_runtime,
                    ),
                    evidence=[
                        raw_chosen_strategy,
                        raw_chosen_runtime,
                    ],
                )
            )

        if has_api_plan and self._has_api_promotion_note(pipeline_result):
            findings.append(
                CopilotFinding(
                    title=self._msg(lang, "finding_api_title"),
                    severity="info",
                    explanation=self._msg(lang, "finding_api_explanation"),
                    evidence=self._extract_api_notes(pipeline_result),
                )
            )

        if rejected_low > 0 or rejected_bad_desc > 0 or weak_desc > 0:
            findings.append(
                CopilotFinding(
                    title=self._msg(lang, "finding_quality_title"),
                    severity="warning" if output_records > 0 else "error",
                    explanation=self._msg(
                        lang,
                        "finding_quality_explanation",
                        rejected_low=rejected_low,
                        rejected_bad_desc=rejected_bad_desc,
                        weak_desc=weak_desc,
                        avg_completeness=f"{avg_completeness:.2f}",
                    ),
                    evidence=[
                        f"rejected_low_completeness={rejected_low}",
                        f"rejected_bad_description={rejected_bad_desc}",
                        f"weak_descriptions={weak_desc}",
                        f"average_completeness={avg_completeness:.2f}",
                    ],
                )
            )

        if recovery_artifacts:
            first = recovery_artifacts[0]
            findings.append(
                CopilotFinding(
                    title=self._msg(lang, "finding_recovery_title"),
                    severity="warning" if output_records == 0 else "info",
                    explanation=self._msg(lang, "finding_recovery_explanation"),
                    evidence=[
                        f"failure_kind={first.get('failure_kind') or 'unknown'}",
                        f"domain={first.get('domain') or 'unknown'}",
                        f"runtime_mode={first.get('runtime_mode') or 'unknown'}",
                    ],
                )
            )

        history_signal = self._build_history_signal(
    pipeline_result,
    history_context or [],
    lang,
)
        if history_signal:
            findings.insert(
                1 if findings else 0,
                CopilotFinding(
                    title=self._msg(lang, "finding_history_title"),
                    severity=history_signal["severity"],
                    explanation=self._msg(
                        lang,
                        "finding_history_explanation",
                        pattern=history_signal["pattern_label"],
                        count=history_signal["count"],
                    ),
                    evidence=history_signal["evidence"],
                ),
            )    

        if not findings and (errors or warnings or diagnostics):
            evidence = []
            if errors:
                evidence.append(errors[0])
            elif warnings:
                evidence.append(warnings[0])
            elif diagnostics:
                evidence.append(diagnostics[0])

            findings.append(
                CopilotFinding(
                    title=self._msg(lang, "finding_mixed_title"),
                    severity="warning",
                    explanation=self._msg(lang, "finding_mixed_explanation"),
                    evidence=evidence,
                )
            )

        return findings[:5]

    def _recommend_action(
        self,
        request_data: dict,
        pipeline_result: dict,
        findings: list[CopilotFinding],
    ) -> str:
        quality = pipeline_result.get("quality_report") or {}
        output_records = int(quality.get("output_records") or 0)

        if pipeline_result.get("abort_reason") or pipeline_result.get("timed_out_stage"):
            return "inspect_timeout_and_retry_with_quick_or_narrower_scope"

        if output_records == 0 and self._looks_like_no_signal_site(pipeline_result):
            return "review_site_fit_or_runtime_constraints_before_retry"

        if output_records == 0 and (pipeline_result.get("recovery_artifacts") or []):
            return "inspect_recovery_artifacts_then_retry"

        if output_records == 0:
            return "retry_after_narrowing_fields_or_reducing_scope"

        if self._has_budget_hit(pipeline_result):
            return "result_is_valid_but_capped_consider_full_or_split_strategy"

        if self._has_api_plan(pipeline_result) and self._has_api_promotion_note(pipeline_result):
            return "prefer_api_path_for_retry"

        rejected_low = int(quality.get("rejected_low_completeness_records") or 0)
        rejected_bad_desc = int(quality.get("rejected_bad_description_records") or 0)
        weak_desc = int(quality.get("weak_description_records") or 0)
        avg_completeness = float(quality.get("average_record_completeness") or 0.0)

        if rejected_low > 0 or rejected_bad_desc > 0 or weak_desc > 0 or avg_completeness < 0.60:
            return "narrow_long_text_fields_or_review_detail_extraction"

        strategy = pipeline_result.get("strategy_decision") or {}
        chosen_strategy = str(strategy.get("chosen_strategy") or "")
        if "adaptive_switch" in chosen_strategy:
            return "review_final_runtime_bias_and_retry_conservatively"

        return "accept_result_and_continue"

    def _build_suggested_retry_payload(
        self,
        request_data: dict,
        pipeline_result: dict,
        recommended_action: str,
        lang: str,
    ) -> CopilotSuggestedPayload:
        payload = self._normalize_payload(request_data)
        narrowed_fields = self._drop_long_text_fields(payload["desired_fields"])
        has_narrowed_fields = narrowed_fields != payload["desired_fields"]

        payload["retry_profile"] = "same_as_input"
        payload["retry_hint"] = self._msg(lang, "payload_hint_same_as_input")

        if recommended_action == "inspect_timeout_and_retry_with_quick_or_narrower_scope":
            payload["retry_profile"] = "scope_down_for_timeout"
            payload["retry_hint"] = self._action_text(lang, recommended_action)
            payload["run_scope"] = "quick"
            if has_narrowed_fields:
                payload["desired_fields"] = narrowed_fields
            return CopilotSuggestedPayload(**payload)

        if recommended_action == "retry_after_narrowing_fields_or_reducing_scope":
            payload["run_scope"] = "quick"
            if has_narrowed_fields:
                payload["retry_profile"] = "narrowed_fields_retry"
                payload["retry_hint"] = self._action_text(lang, recommended_action)
                payload["desired_fields"] = narrowed_fields
            else:
                payload["retry_profile"] = "safer_retry"
                payload["retry_hint"] = self._msg(lang, "payload_hint_safer_retry")
            return CopilotSuggestedPayload(**payload)

        if recommended_action == "narrow_long_text_fields_or_review_detail_extraction":
            payload["retry_profile"] = "narrowed_fields_retry"
            payload["retry_hint"] = self._action_text(lang, recommended_action)
            if has_narrowed_fields:
                payload["desired_fields"] = narrowed_fields
            return CopilotSuggestedPayload(**payload)

        if recommended_action == "inspect_recovery_artifacts_then_retry":
            payload["retry_profile"] = "safer_retry"
            payload["retry_hint"] = self._msg(lang, "payload_hint_safer_retry")
            payload["run_scope"] = "quick"
            if has_narrowed_fields:
                payload["desired_fields"] = narrowed_fields
            return CopilotSuggestedPayload(**payload)
        
        if recommended_action == "review_site_fit_or_runtime_constraints_before_retry":
            payload["retry_profile"] = "safer_retry"
            payload["retry_hint"] = self._action_text(lang, recommended_action)
            payload["run_scope"] = "quick"
            if has_narrowed_fields:
                payload["desired_fields"] = narrowed_fields
            return CopilotSuggestedPayload(**payload)

        if recommended_action == "prefer_api_path_for_retry":
            payload["retry_profile"] = "keep_api_bias"
            payload["retry_hint"] = self._action_text(lang, recommended_action)
            return CopilotSuggestedPayload(**payload)

        if recommended_action == "result_is_valid_but_capped_consider_full_or_split_strategy":
            payload["retry_profile"] = "split_strategy_hint_for_budget_cap"
            payload["retry_hint"] = self._action_text(lang, recommended_action)
            return CopilotSuggestedPayload(**payload)

        if recommended_action == "review_final_runtime_bias_and_retry_conservatively":
            payload["retry_profile"] = "safer_retry"
            payload["retry_hint"] = self._action_text(lang, recommended_action)
            payload["run_scope"] = "quick"
            if has_narrowed_fields:
                payload["desired_fields"] = narrowed_fields
            return CopilotSuggestedPayload(**payload)

        return CopilotSuggestedPayload(**payload)

    def _pick_ui_focus(
        self,
        pipeline_result: dict,
        findings: list[CopilotFinding],
        recommended_action: str,
    ) -> str:
        if pipeline_result.get("abort_reason") or pipeline_result.get("timed_out_stage"):
            return "abort"

        if recommended_action == "review_site_fit_or_runtime_constraints_before_retry":
            return "diagnostics"

        if pipeline_result.get("recovery_artifacts"):
            return "recovery_artifacts"

        if self._has_budget_hit(pipeline_result):
            return "diagnostics"

        if recommended_action == "prefer_api_path_for_retry":
            return "strategy"

        quality = pipeline_result.get("quality_report") or {}
        if int(quality.get("rejected_low_completeness_records") or 0) > 0:
            return "quality"

        return "result"

    def _build_operator_notes(
        self,
        pipeline_result: dict,
        recommended_action: str,
        lang: str,
        history_context: list[dict] | None = None,
    ) -> list[str]:
        notes: list[str] = []

        strategy = pipeline_result.get("strategy_decision") or {}
        chosen_strategy = str(strategy.get("chosen_strategy") or "").strip()
        final_runtime = str(
            pipeline_result.get("final_runtime_mode")
            or strategy.get("chosen_runtime_mode")
            or ""
        ).strip()

        strategy_human = self._humanize_strategy(chosen_strategy, lang) if chosen_strategy else ""
        runtime_human = self._humanize_runtime(final_runtime, lang) if final_runtime else ""

        if strategy_human and runtime_human:
            notes.append(
                self._msg(
                    lang,
                    "note_final_strategy_runtime",
                    strategy=strategy_human,
                    runtime=runtime_human,
                )
            )
        elif strategy_human:
            notes.append(
                self._msg(
                    lang,
                    "note_final_strategy_only",
                    strategy=strategy_human,
                )
            )
        elif runtime_human:
            notes.append(
                self._msg(
                    lang,
                    "note_final_runtime_only",
                    runtime=runtime_human,
                )
            )

        if recommended_action == "prefer_api_path_for_retry":
            notes.append(self._msg(lang, "note_api_retry"))

        if recommended_action == "result_is_valid_but_capped_consider_full_or_split_strategy":
            notes.append(self._msg(lang, "note_budget_cap"))

        if recommended_action == "narrow_long_text_fields_or_review_detail_extraction":
            notes.append(self._msg(lang, "note_trim_longtext"))

        if pipeline_result.get("recovery_artifacts"):
            notes.append(self._msg(lang, "note_recovery"))

        if self._looks_like_no_signal_site(pipeline_result):
            notes.append(self._msg(lang, "note_no_signal"))

        if self._has_browser_runtime_block(pipeline_result):
            notes.append(self._msg(lang, "note_browser_blocked"))    

        history_signal = self._build_history_signal(
            pipeline_result,
            history_context or [],
            lang,
        )
        if history_signal:
            notes.append(
                self._msg(
                    lang,
                    "note_history_pattern",
                    pattern=history_signal["pattern_label"],
                    count=history_signal["count"],
                )
            )    

        return notes[:6]

    def _normalize_payload(self, request_data: dict) -> dict:
        task_text = str(request_data.get("task_text") or "").strip()
        targets = request_data.get("targets") or []
        desired_fields = request_data.get("desired_fields") or []
        output_format = str(request_data.get("output_format") or "json").strip() or "json"
        run_scope = str(request_data.get("run_scope") or "standard").strip() or "standard"

        return {
            "task_text": task_text,
            "targets": [str(x).strip() for x in targets if str(x).strip()],
            "desired_fields": [str(x).strip() for x in desired_fields if str(x).strip()],
            "output_format": output_format,
            "run_scope": run_scope,
        }

    def _drop_long_text_fields(self, fields: list[str]) -> list[str]:
        result = [
            str(field)
            for field in fields
            if str(field).lower() not in LONG_TEXT_FIELDS
        ]

        if result:
            return result

        return list(fields)
    
    def _has_browser_runtime_block(self, pipeline_result: dict) -> bool:
        for note in self._diagnostics_notes(pipeline_result):
            lowered = note.lower()

            if note.startswith("Adaptive switch skipped:") and "browser" in lowered:
                return True

            if note.startswith("Adaptive switch rollback:") and "notimplementederror" in lowered:
                return True

        return False


    def _extract_browser_block_notes(self, pipeline_result: dict) -> list[str]:
        result: list[str] = []

        for note in self._diagnostics_notes(pipeline_result):
            lowered = note.lower()

            if note.startswith("Adaptive switch skipped:") and "browser" in lowered:
                result.append(note)
            elif note.startswith("Adaptive switch rollback:") and "notimplementederror" in lowered:
                result.append(note)

        return result[:2]


    def _looks_like_hard_domain_block(self, pipeline_result: dict) -> bool:
        warnings = pipeline_result.get("warnings") or []
        return any(str(w).startswith("[KNOWN HARD DOMAIN]") for w in warnings)

    def _extract_hard_domain_notes(self, pipeline_result: dict) -> list[str]:
        warnings = pipeline_result.get("warnings") or []
        return [str(w) for w in warnings if str(w).startswith("[KNOWN HARD DOMAIN]")]

    def _looks_like_no_signal_site(self, pipeline_result: dict) -> bool:
        warnings = [str(x).strip().lower() for x in (pipeline_result.get("warnings") or []) if str(x).strip()]
        build_summary = str(pipeline_result.get("build_summary") or "").strip().lower()
        exploration_summary = str(pipeline_result.get("exploration_summary") or "").strip().lower()
        recovery_artifacts = pipeline_result.get("recovery_artifacts") or []

        score = 0

        if "manual_review" in build_summary or "manual_review_needed" in exploration_summary:
            score += 1

        if any("no listing records extracted" in item for item in warnings):
            score += 1

        recovery_notes = []
        for artifact in recovery_artifacts:
            for note in artifact.get("notes") or []:
                text = str(note).strip().lower()
                if text:
                    recovery_notes.append(text)

        if any("no strong extraction signals" in note for note in recovery_notes):
            score += 1

        return score >= 2


    def _extract_no_signal_evidence(self, pipeline_result: dict) -> list[str]:
        evidence: list[str] = []

        build_summary = str(pipeline_result.get("build_summary") or "").strip()
        exploration_summary = str(pipeline_result.get("exploration_summary") or "").strip()
        warnings = [str(x).strip() for x in (pipeline_result.get("warnings") or []) if str(x).strip()]
        recovery_artifacts = pipeline_result.get("recovery_artifacts") or []

        if build_summary and "manual_review" in build_summary.lower():
            evidence.append("build_summary=manual_review")

        if exploration_summary and "manual_review_needed" in exploration_summary.lower():
            evidence.append("exploration=manual_review_needed")

        for warning in warnings:
            if "No listing records extracted" in warning:
                evidence.append(warning)
                break

        for artifact in recovery_artifacts:
            for note in artifact.get("notes") or []:
                text = str(note).strip()
                if "No strong extraction signals" in text:
                    evidence.append(text)
                    return evidence[:4]

        return evidence[:4]

    def _has_budget_hit(self, pipeline_result: dict) -> bool:
        for note in self._extract_budget_notes(pipeline_result):
            payload = note.split("Budget hits:", 1)[1] if "Budget hits:" in note else note

            for chunk in payload.split(","):
                part = chunk.strip().lower()

                if not part.startswith("max_"):
                    continue

                if "=hit(" in part:
                    return True

        return False

    def _extract_budget_notes(self, pipeline_result: dict) -> list[str]:
        return [
            note
            for note in self._diagnostics_notes(pipeline_result)
            if note.startswith("Budget hits:")
        ][:2]

    def _has_api_plan(self, pipeline_result: dict) -> bool:
        return bool(pipeline_result.get("has_api_plan"))

    def _is_suspicious_api_note(self, note: str) -> bool:
        raw = str(note or "").strip().lower()
        if not raw:
            return False

        if "__challenge" in raw or "challenge.js" in raw:
            return True

        if "source=js_bundle" in raw and "js_scanned_no_api" in raw:
            return True

        if "records_api=false" in raw and "json=false" in raw:
            return True

        return False

    def _is_valid_api_discovery_note(self, note: str) -> bool:
        raw = str(note or "").strip()
        lowered = raw.lower()

        if not raw:
            return False

        if self._is_suspicious_api_note(raw):
            return False

        if raw.startswith("API discovery promoted"):
            return True

        if raw.startswith("API discovery best candidate:"):
            return True

        if raw.startswith("API candidate #"):
            if "records_api=True" in raw or "json=True" in raw:
                return True
            if "endpoint=" in raw or "records_path=" in raw:
                return True

        return False

    def _has_api_promotion_note(self, pipeline_result: dict) -> bool:
        for note in self._diagnostics_notes(pipeline_result):
            if not self._is_valid_api_discovery_note(note):
                continue

            if note.startswith("API discovery best candidate:"):
                return True
            if note.startswith("API discovery promoted"):
                return True

        return False

    def _extract_api_notes(self, pipeline_result: dict) -> list[str]:
        return [
            note
            for note in self._diagnostics_notes(pipeline_result)
            if self._is_valid_api_discovery_note(note)
        ][:3]

    def _diagnostics_notes(self, pipeline_result: dict) -> list[str]:
        return [
            str(note).strip()
            for note in (pipeline_result.get("diagnostics_notes") or [])
            if str(note).strip()
        ]