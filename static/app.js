const I18N = {
  en: {
    appTitle: "Scrape Task Estimator",
    appSubtitle: "Pipeline operator UI",
    navNewRun: "New Run",
    navHistory: "Pipeline History",
    navApiDocs: "API Docs",

    clientBriefTitle: "Pipeline Request",
    taskTextLabel: "Task text",
    taskTextPlaceholder: "Describe what to scrape and from where...",
    targetUrlsLabel: "Target URLs",
    targetsPlaceholder: "One URL per line",
    desiredFieldsLabel: "Desired fields",
    outputFormatLabel: "Output format",
    runScopeLabel: "Run scope",
    presetLabel: "Preset",
    runScopeHintQuick: "Quick run: very short diagnostic pass with tiny limits.",
    runScopeHintStandard: "Standard run: balanced coverage for normal operator work.",
    runScopeHintFull: "Full run: broader traversal, but still limited by runtime safety budgets.",

    progressWaitingServer: "Server is processing the pipeline...",
    progressResponseReceived: "Server response received...",
    progressRendering: "Rendering result...",
    progressClientEstimateNote: "Client-side progress is approximate. Actual pipeline stages run on the server.",
    progressClientFinishedNote: "Server response received. Result rendered.",
    progressClientFailedNote: "Run ended with an error. Progress above was approximate.",

    runPipelineBtn: "Run pipeline",
    runPipelineBtnLoading: "Running...",
    fillSampleBtn: "Load sample",
    clearBtn: "Clear",
    manualPreset: "— manual —",
    booksStandardPreset: "Books · standard",
    booksQuickPreset: "Books · quick",
    quotesQuickPreset: "Quotes · quick",
    dummyjsonApiPreset: "DummyJSON API",

    pipelineResultTitle: "Pipeline Result",
    copyJsonBtn: "Copy JSON",
    retryLastBtn: "Retry run",
    retryLastBtnLoading: "Retrying...",
    openRunBtn: "Open run",
    downloadExportBtn: "Download",
    emptyStateTitle: "Run a pipeline request",
    emptyStateText: "Submit a request to see pipeline status, diagnostics, export info, and recovery traces.",

    runSummaryTitle: "Pipeline run",
    outputRecordsCardLabel: "Output records",
    pagesFetchedCardLabel: "Pages fetched",
    diagnosticsCountCardLabel: "Diagnostics",
    errorsCardLabel: "Errors",

    exportTitle: "Export",
    strategyTitle: "Strategy",
    diagnosticsTitle: "Diagnostics notes",
    selfHealingTitle: "Self-healing",
    abortTitle: "Abort / timeout",
    qualityTitle: "Quality summary",
    recoveryArtifactsTitle: "Recovery artifacts",
    previewRecordsTitle: "Preview records",
    rawJsonTitle: "Raw JSON",
    copilotTitle: "Copilot",
    copilotSubtitle: "Post-run operator guidance based on the current pipeline result.",
    copilotSummaryTitle: "Summary",
    copilotActionTitle: "Recommended action",
    copilotFindingsTitle: "Top findings",
    copilotSuggestedPayloadTitle: "Suggested retry payload",
    copilotNotesTitle: "Operator notes",
    applyCopilotBtn: "Apply suggestion",
    copilotEmptyState: "Copilot analysis will appear after a pipeline run.",
    copilotLoadingState: "Analyzing current run...",
    copilotRequestFailed: "Copilot analysis is unavailable for this run.",
    copilotSuggestionApplied: "Copilot suggestion applied to the form.",
    noCopilotFindings: "No copilot findings.",
    noCopilotNotes: "No operator notes.",

    statusTaskTextRequired: "Task text is required.",
    statusRequestFailed: "Request failed.",
    statusRunCompleted: "Pipeline run completed.",
    statusRunError: "Pipeline run returned an error state.",
    statusNothingToCopy: "Nothing to copy yet.",
    statusNothingToRetry: "Nothing to retry yet.",
    statusRetryStarted: "Retry started...",
    statusJsonCopied: "JSON copied.",
    statusErrorPrefix: "Error:",

    labelPipelineRunId: "Pipeline run ID",
    labelRunId: "Saved run ID",
    labelTaskType: "Task type",
    labelRuntimePlan: "Runtime plan",
    labelRuntime: "Runtime",
    labelRunnerStatus: "Runner",
    labelCleanerStatus: "Cleaner",
    labelHasApiPlan: "API plan",
    labelFormat: "Format",
    labelFilename: "Filename",
    labelPath: "Path",
    labelChosenStrategy: "Chosen strategy",
    labelChosenRuntime: "Chosen runtime",
    labelReason: "Reason",
    labelFailureKind: "Failure kind",
    labelDomain: "Domain",
    labelTraversal: "Traversal",
    labelHits: "Failure memory hits",
    labelRecoveryActions: "Recovery actions",
    labelCurrentFailure: "Current failure kind",
    labelAbortReason: "Abort reason",
    labelTimedOutStage: "Timed out stage",
    labelWarningsCount: "Warnings",
    labelErrorsCount: "Errors",
    labelScope: "Scope",
    labelTargets: "Targets",
    labelFields: "Fields",
    labelAvgCompleteness: "Avg completeness",
    labelMinThreshold: "Min threshold",
    labelRejectedLowCompleteness: "Rejected low completeness",
    labelRejectedBadDescription: "Rejected bad description",
    labelWeakDescriptions: "Weak descriptions",
    labelMoreNotes: "more notes in raw JSON",

    yes: "yes",
    no: "no",
    none: "none",
    notAvailable: "not available",
    noDiagnostics: "No diagnostics notes.",
    noRecoveryArtifacts: "No recovery artifacts.",
    noPreviewRecords: "No preview records.",
    noAbortInfo: "No abort or timeout information.",
    noSelfHealingInfo: "No active self-healing signals.",
    runtimeUnknown: "unknown runtime",
    artifactSignals: "Signals",
    artifactNotes: "Notes",

    runnerPillPrefix: "runner",
    cleanerPillPrefix: "cleaner",
    apiPlanOn: "API",
    apiPlanYes: "ready",
    apiPlanNo: "none",

    sampleTaskText: "Scrape product title, price, url and description from product listing pages.",
    sampleTargets: "https://books.toscrape.com/",
    sampleDesiredFields: "title, price, url, description",
    progressIdle: "Ready to start.",
    progressPreparing: "Preparing request...",
    progressSending: "Sending request...",
    progressProbing: "Probing targets...",
    progressRunning: "Running pipeline...",
    progressCleaning: "Cleaning results...",
    progressExporting: "Preparing export...",
    progressCompleted: "Completed.",
    progressFailed: "Run finished with an error."
  },

    uk: {
    appTitle: "Оцінювач завдань зі скрейпінгу",
    appSubtitle: "Робочий інтерфейс оператора",
    navNewRun: "Новий запуск",
    navHistory: "Історія запусків",
    navApiDocs: "Документація API",

    clientBriefTitle: "Запит до pipeline",
    taskTextLabel: "Текст завдання",
    taskTextPlaceholder: "Опиши, що саме треба витягнути і звідки.",
    targetUrlsLabel: "Цільові URL",
    targetsPlaceholder: "Один URL на рядок",
    desiredFieldsLabel: "Потрібні поля",
    outputFormatLabel: "Формат виводу",
    runScopeLabel: "Обсяг запуску",
    presetLabel: "Пресет",
    runScopeHintQuick: "Quick-запуск: дуже короткий діагностичний прохід із малими лімітами.",
    runScopeHintStandard: "Standard-запуск: збалансоване покриття для звичайної операторської роботи.",
    runScopeHintFull: "Full-запуск: ширший обхід, але все одно з обмеженнями безпеки runtime.",

    progressWaitingServer: "Сервер виконує pipeline...",
    progressResponseReceived: "Відповідь сервера отримано...",
    progressRendering: "Відмальовую результат...",
    progressClientEstimateNote: "Прогрес на клієнті приблизний. Реальні етапи pipeline виконуються на сервері.",
    progressClientFinishedNote: "Відповідь сервера отримано. Результат відображено.",
    progressClientFailedNote: "Запуск завершився з помилкою. Прогрес вище був приблизним.",

    runPipelineBtn: "Запустити pipeline",
    runPipelineBtnLoading: "Запуск...",
    fillSampleBtn: "Завантажити приклад",
    clearBtn: "Очистити",
    manualPreset: "— вручну —",
    booksStandardPreset: "Books · standard",
    booksQuickPreset: "Books · quick",
    quotesQuickPreset: "Quotes · quick",
    dummyjsonApiPreset: "DummyJSON API",

    pipelineResultTitle: "Результат запуску",
    copyJsonBtn: "Скопіювати JSON",
    retryLastBtn: "Повторити запуск",
    retryLastBtnLoading: "Повторний запуск...",
    openRunBtn: "Відкрити запуск",
    downloadExportBtn: "Завантажити",
    emptyStateTitle: "Запусти pipeline-запит",
    emptyStateText: "Після запуску тут з’являться статус, діагностика, експорт і сліди відновлення.",

    runSummaryTitle: "Запуск pipeline",
    outputRecordsCardLabel: "Вихідні записи",
    pagesFetchedCardLabel: "Завантажені сторінки",
    diagnosticsCountCardLabel: "Діагностика",
    errorsCardLabel: "Помилки",

    exportTitle: "Експорт",
    strategyTitle: "Стратегія",
    diagnosticsTitle: "Нотатки діагностики",
    selfHealingTitle: "Самовідновлення",
    abortTitle: "Аварійне завершення",
    qualityTitle: "Підсумок якості",
    recoveryArtifactsTitle: "Артефакти відновлення",
    previewRecordsTitle: "Попередній перегляд",
    rawJsonTitle: "Сирий JSON",
    copilotTitle: "Copilot",
    copilotSubtitle: "Післязапускова підказка для оператора на основі поточного результату pipeline.",
    copilotSummaryTitle: "Підсумок",
    copilotActionTitle: "Рекомендована дія",
    copilotFindingsTitle: "Головні висновки",
    copilotSuggestedPayloadTitle: "Рекомендований retry payload",
    copilotNotesTitle: "Нотатки для оператора",
    applyCopilotBtn: "Застосувати підказку",
    copilotEmptyState: "Аналіз Copilot з’явиться після запуску pipeline.",
    copilotLoadingState: "Аналізую поточний запуск...",
    copilotRequestFailed: "Аналіз Copilot недоступний для цього запуску.",
    copilotSuggestionApplied: "Підказку Copilot застосовано до форми.",
    noCopilotFindings: "Немає висновків Copilot.",
    noCopilotNotes: "Немає нотаток для оператора.",

    statusTaskTextRequired: "Потрібно вказати текст завдання.",
    statusRequestFailed: "Запит не виконано.",
    statusRunCompleted: "Запуск завершено.",
    statusRunError: "Запуск завершився з помилкою.",
    statusNothingToCopy: "Поки що нічого копіювати.",
    statusNothingToRetry: "Поки що нічого повторювати.",
    statusRetryStarted: "Повторний запуск розпочато...",
    statusJsonCopied: "JSON скопійовано.",
    statusErrorPrefix: "Помилка:",

    labelPipelineRunId: "ID запуску pipeline",
    labelRunId: "Збережений ID",
    labelTaskType: "Тип завдання",
    labelRuntimePlan: "План виконання",
    labelRuntime: "Режим",
    labelRunnerStatus: "Виконання",
    labelCleanerStatus: "Очищення",
    labelHasApiPlan: "API-план",
    labelFormat: "Формат",
    labelFilename: "Назва файлу",
    labelPath: "Шлях",
    labelChosenStrategy: "Обрана стратегія",
    labelChosenRuntime: "Обраний режим",
    labelReason: "Причина",
    labelFailureKind: "Тип збою",
    labelDomain: "Домен",
    labelTraversal: "Обхід",
    labelHits: "Збіги у пам’яті збоїв",
    labelRecoveryActions: "Дії відновлення",
    labelCurrentFailure: "Поточний тип збою",
    labelAbortReason: "Причина аварійного завершення",
    labelTimedOutStage: "Етап таймауту",
    labelWarningsCount: "Попередження",
    labelErrorsCount: "Помилки",
    labelScope: "Обсяг",
    labelTargets: "Цілі",
    labelFields: "Поля",
    labelAvgCompleteness: "Сер. повнота",
    labelMinThreshold: "Мін. поріг",
    labelRejectedLowCompleteness: "Відхилено через неповноту",
    labelRejectedBadDescription: "Відхилено через поганий опис",
    labelWeakDescriptions: "Слабкі описи",
    labelMoreNotes: "ще нотаток у сирому JSON",

    yes: "так",
    no: "ні",
    none: "немає",
    notAvailable: "недоступно",
    noDiagnostics: "Немає нотаток діагностики.",
    noRecoveryArtifacts: "Немає артефактів відновлення.",
    noPreviewRecords: "Немає записів для перегляду.",
    noAbortInfo: "Немає інформації про аварійне завершення.",
    noSelfHealingInfo: "Немає активних сигналів самовідновлення.",
    runtimeUnknown: "невідомий режим",
    artifactSignals: "Сигнали",
    artifactNotes: "Нотатки",

    runnerPillPrefix: "виконання",
    cleanerPillPrefix: "очищення",
    apiPlanOn: "API",
    apiPlanYes: "готово",
    apiPlanNo: "немає",

    sampleTaskText: "Витягни назву товару, ціну, URL і опис зі сторінок каталогу товарів.",
    sampleTargets: "https://books.toscrape.com/",
    sampleDesiredFields: "title, price, url, description",
    progressIdle: "Готово до запуску.",
    progressPreparing: "Підготовка запиту...",
    progressSending: "Надсилання запиту...",
    progressProbing: "Перевірка цілей...",
    progressRunning: "Виконання pipeline...",
    progressCleaning: "Очищення результатів...",
    progressExporting: "Підготовка експорту...",
    progressCompleted: "Завершено.",
    progressFailed: "Запуск завершився з помилкою."
  },

  de: {
    appTitle: "Scrape Task Estimator",
    appSubtitle: "Pipeline-Operator-Oberfläche",
    navNewRun: "Neuer Lauf",
    navHistory: "Pipeline-Verlauf",
    navApiDocs: "API-Dokumentation",

    clientBriefTitle: "Pipeline-Anfrage",
    taskTextLabel: "Aufgabentext",
    taskTextPlaceholder: "Beschreibe, was extrahiert werden soll und von wo...",
    targetUrlsLabel: "Ziel-URLs",
    targetsPlaceholder: "Eine URL pro Zeile",
    desiredFieldsLabel: "Benötigte Felder",
    outputFormatLabel: "Ausgabeformat",
    runScopeLabel: "Laufumfang",
    presetLabel: "Preset",
    runScopeHintQuick: "Quick-Lauf: sehr kurzer Diagnoselauf mit kleinen Limits.",
    runScopeHintStandard: "Standard-Lauf: ausgewogene Abdeckung für normale Operator-Arbeit.",
    runScopeHintFull: "Full-Lauf: breiterer Durchlauf, aber weiterhin durch Runtime-Sicherheitslimits begrenzt.",

    progressWaitingServer: "Server verarbeitet die Pipeline...",
    progressResponseReceived: "Serverantwort erhalten...",
    progressRendering: "Ergebnis wird gerendert...",
    progressClientEstimateNote: "Der clientseitige Fortschritt ist nur näherungsweise. Die echten Pipeline-Stufen laufen auf dem Server.",
    progressClientFinishedNote: "Serverantwort erhalten. Ergebnis dargestellt.",
    progressClientFailedNote: "Der Lauf endete mit einem Fehler. Der obige Fortschritt war nur näherungsweise.",

    runPipelineBtn: "Pipeline starten",
    runPipelineBtnLoading: "Läuft...",
    fillSampleBtn: "Beispiel laden",
    clearBtn: "Zurücksetzen",
    manualPreset: "— manuell —",
    booksStandardPreset: "Books · standard",
    booksQuickPreset: "Books · quick",
    quotesQuickPreset: "Quotes · quick",
    dummyjsonApiPreset: "DummyJSON API",

    pipelineResultTitle: "Pipeline-Ergebnis",
    copyJsonBtn: "JSON kopieren",
    retryLastBtn: "Erneut starten",
    retryLastBtnLoading: "Erneuter Start...",
    openRunBtn: "Lauf öffnen",
    downloadExportBtn: "Herunterladen",
    emptyStateTitle: "Starte eine Pipeline-Anfrage",
    emptyStateText: "Nach dem Start erscheinen hier Status, Diagnostik, Export und Recovery-Spuren.",

    runSummaryTitle: "Pipeline-Lauf",
    outputRecordsCardLabel: "Ausgabedatensätze",
    pagesFetchedCardLabel: "Geladene Seiten",
    diagnosticsCountCardLabel: "Diagnostik",
    errorsCardLabel: "Fehler",

    exportTitle: "Export",
    strategyTitle: "Strategie",
    diagnosticsTitle: "Diagnostiknotizen",
    selfHealingTitle: "Self-healing",
    abortTitle: "Abbruch / Timeout",
    qualityTitle: "Qualitätsübersicht",
    recoveryArtifactsTitle: "Recovery-Artefakte",
    previewRecordsTitle: "Vorschau-Datensätze",
    rawJsonTitle: "Rohes JSON",
    copilotTitle: "Copilot",
    copilotSubtitle: "Post-Run-Hinweise für den Operator auf Basis des aktuellen Pipeline-Ergebnisses.",
    copilotSummaryTitle: "Zusammenfassung",
    copilotActionTitle: "Empfohlene Aktion",
    copilotFindingsTitle: "Wichtigste Erkenntnisse",
    copilotSuggestedPayloadTitle: "Empfohlener Retry-Payload",
    copilotNotesTitle: "Operator-Notizen",
    applyCopilotBtn: "Vorschlag anwenden",
    copilotEmptyState: "Die Copilot-Analyse erscheint nach einem Pipeline-Lauf.",
    copilotLoadingState: "Aktueller Lauf wird analysiert...",
    copilotRequestFailed: "Die Copilot-Analyse ist für diesen Lauf nicht verfügbar.",
    copilotSuggestionApplied: "Der Copilot-Vorschlag wurde auf das Formular angewendet.",
    noCopilotFindings: "Keine Copilot-Erkenntnisse.",
    noCopilotNotes: "Keine Operator-Notizen.",

    statusTaskTextRequired: "Der Aufgabentext ist erforderlich.",
    statusRequestFailed: "Anfrage fehlgeschlagen.",
    statusRunCompleted: "Pipeline-Lauf abgeschlossen.",
    statusRunError: "Pipeline-Lauf hat einen Fehlerstatus zurückgegeben.",
    statusNothingToCopy: "Noch nichts zum Kopieren vorhanden.",
    statusNothingToRetry: "Noch nichts zum erneuten Starten vorhanden.",
    statusRetryStarted: "Erneuter Start läuft...",
    statusJsonCopied: "JSON kopiert.",
    statusErrorPrefix: "Fehler:",

    labelPipelineRunId: "Pipeline-Lauf-ID",
    labelRunId: "Gespeicherte Lauf-ID",
    labelTaskType: "Aufgabentyp",
    labelRuntimePlan: "Runtime-Plan",
    labelRuntime: "Runtime",
    labelRunnerStatus: "Runner",
    labelCleanerStatus: "Cleaner",
    labelHasApiPlan: "API-Plan",
    labelFormat: "Format",
    labelFilename: "Dateiname",
    labelPath: "Pfad",
    labelChosenStrategy: "Gewählte Strategie",
    labelChosenRuntime: "Gewählte Runtime",
    labelReason: "Begründung",
    labelFailureKind: "Fehlertyp",
    labelDomain: "Domain",
    labelTraversal: "Traversal",
    labelHits: "Failure memory hits",
    labelRecoveryActions: "Recovery actions",
    labelCurrentFailure: "Current failure kind",
    labelAbortReason: "Abbruchgrund",
    labelTimedOutStage: "Timeout-Stufe",
    labelWarningsCount: "Warnungen",
    labelErrorsCount: "Fehler",
    labelScope: "Umfang",
    labelTargets: "Ziele",
    labelFields: "Felder",
    labelAvgCompleteness: "Ø Vollständigkeit",
    labelMinThreshold: "Min. Schwelle",
    labelRejectedLowCompleteness: "Verworfen low completeness",
    labelRejectedBadDescription: "Verworfen bad description",
    labelWeakDescriptions: "Weak descriptions",
    labelMoreNotes: "weitere Notizen im raw JSON",

    yes: "ja",
    no: "nein",
    none: "keine",
    notAvailable: "nicht verfügbar",
    noDiagnostics: "Keine Diagnostiknotizen.",
    noRecoveryArtifacts: "Keine Recovery-Artefakte.",
    noPreviewRecords: "Keine Vorschau-Datensätze.",
    noAbortInfo: "Keine Abbruch- oder Timeout-Informationen.",
    noSelfHealingInfo: "Keine aktiven Self-healing-Signale.",
    runtimeUnknown: "unbekannte Runtime",
    artifactSignals: "Signale",
    artifactNotes: "Notizen",

    runnerPillPrefix: "Runner",
    cleanerPillPrefix: "Cleaner",
    apiPlanOn: "API",
    apiPlanYes: "bereit",
    apiPlanNo: "keiner",

    sampleTaskText: "Scrape product title, price, url and description from product listing pages.",
    sampleTargets: "https://books.toscrape.com/",
    sampleDesiredFields: "title, price, url, description",
    progressIdle: "Bereit zum Start.",
    progressPreparing: "Anfrage wird vorbereitet...",
    progressSending: "Anfrage wird gesendet...",
    progressProbing: "Ziele werden geprüft...",
    progressRunning: "Pipeline wird ausgeführt...",
    progressCleaning: "Ergebnisse werden bereinigt...",
    progressExporting: "Export wird vorbereitet...",
    progressCompleted: "Abgeschlossen.",
    progressFailed: "Lauf mit Fehler beendet."
  }
};

const PRESETS = {
  books_standard: {
    labelKey: "booksStandardPreset",
    task_text: "Scrape product title, price, url and description from product listing pages.",
    targets: "https://books.toscrape.com/",
    desired_fields: "title, price, url, description",
    output_format: "json",
    run_scope: "standard"
  },
  books_quick: {
    labelKey: "booksQuickPreset",
    task_text: "Scrape product title, price, url and description from product listing pages.",
    targets: "https://books.toscrape.com/",
    desired_fields: "title, price, url, description",
    output_format: "json",
    run_scope: "quick"
  },
  quotes_quick: {
    labelKey: "quotesQuickPreset",
    task_text: "Scrape quote text, author and url from quote listing pages.",
    targets: "https://quotes.toscrape.com/",
    desired_fields: "title, description, url",
    output_format: "json",
    run_scope: "quick"
  },
  dummyjson_api: {
    labelKey: "dummyjsonApiPreset",
    task_text: "Scrape product title, price, url and description from API results.",
    targets: "https://dummyjson.com/products",
    desired_fields: "title, price, url, description",
    output_format: "json",
    run_scope: "quick"
  }
};

function getLang() {
  return localStorage.getItem("agent1_lang") || "en";
}

function setLang(lang) {
  localStorage.setItem("agent1_lang", lang);
}

function t(key) {
  const lang = getLang();
  return I18N[lang]?.[key] ?? I18N.en[key] ?? key;
}

function getRunScopeHintKey(scope) {
  const normalized = String(scope || "standard").trim().toLowerCase();

  if (normalized === "quick") return "runScopeHintQuick";
  if (normalized === "full") return "runScopeHintFull";
  return "runScopeHintStandard";
}

function refreshRunScopeHint() {
  const el = document.getElementById("runScopeHint");
  const select = document.getElementById("run_scope");
  if (!el || !select) return;

  el.textContent = t(getRunScopeHintKey(select.value || "standard"));
}

function setPipelineProgressNote(textKey = null, state = "running") {
  const note = document.getElementById("pipelineProgressNote");
  if (!note) return;

  if (!textKey) {
    note.classList.add("hidden");
    note.textContent = "";
    return;
  }

  note.classList.remove("hidden");
  note.textContent = t(textKey);
  note.dataset.state = state;
}

function parseTargets(raw) {
  return raw
    .split("\n")
    .map(x => x.trim())
    .filter(Boolean);
}

function parseFields(raw) {
  return raw
    .split(",")
    .map(x => x.trim())
    .filter(Boolean);
}

function setStatus(message, type = "success") {
  const el = document.getElementById("formStatus");
  el.classList.remove("hidden", "error", "success");
  el.classList.add(type);
  el.textContent = message;
}

function clearStatus() {
  const el = document.getElementById("formStatus");
  el.classList.add("hidden");
  el.textContent = "";
  el.classList.remove("error", "success");
}

let pipelineProgressTimer = null;
let pipelineProgressValue = 0;

function progressTextKeyByValue(value) {
  if (value < 12) return "progressPreparing";
  if (value < 22) return "progressSending";
  if (value < 78) return "progressWaitingServer";
  if (value < 92) return "progressResponseReceived";
  return "progressRendering";
}

function updatePipelineProgress(value, textKey = null, state = "running") {
  pipelineProgressValue = Math.max(0, Math.min(100, Math.round(value)));

  const wrap = document.getElementById("pipelineProgressWrap");
  const bar = document.getElementById("pipelineProgressBar");
  const label = document.getElementById("pipelineProgressLabel");
  const percent = document.getElementById("pipelineProgressPercent");

  if (!wrap || !bar || !label || !percent) return;

  wrap.classList.remove("hidden", "running", "success", "error");
  wrap.classList.add(state);
  wrap.setAttribute("aria-hidden", "false");

  bar.style.width = `${pipelineProgressValue}%`;
  percent.textContent = `${pipelineProgressValue}%`;
  label.textContent = t(textKey || progressTextKeyByValue(pipelineProgressValue));
}

function startPipelineProgress() {
  if (pipelineProgressTimer) {
    clearInterval(pipelineProgressTimer);
    pipelineProgressTimer = null;
  }

  updatePipelineProgress(6, "progressPreparing", "running");
  setPipelineProgressNote("progressClientEstimateNote", "running");

  pipelineProgressTimer = setInterval(() => {
    if (pipelineProgressValue >= 68) return;

    let step = 0;

    if (pipelineProgressValue < 16) step = 4;
    else if (pipelineProgressValue < 28) step = 3;
    else if (pipelineProgressValue < 44) step = 2;
    else step = 1;

    updatePipelineProgress(Math.min(68, pipelineProgressValue + step), null, "running");
  }, 900);
}

function finishPipelineProgress(success = true) {
  if (pipelineProgressTimer) {
    clearInterval(pipelineProgressTimer);
    pipelineProgressTimer = null;
  }

  if (success) {
    updatePipelineProgress(100, "progressCompleted", "success");
    setPipelineProgressNote("progressClientFinishedNote", "success");
  } else {
    updatePipelineProgress(100, "progressFailed", "error");
    setPipelineProgressNote("progressClientFailedNote", "error");
  }
}

function resetPipelineProgress() {
  if (pipelineProgressTimer) {
    clearInterval(pipelineProgressTimer);
    pipelineProgressTimer = null;
  }

  pipelineProgressValue = 0;

  const wrap = document.getElementById("pipelineProgressWrap");
  const bar = document.getElementById("pipelineProgressBar");
  const label = document.getElementById("pipelineProgressLabel");
  const percent = document.getElementById("pipelineProgressPercent");

  if (!wrap || !bar || !label || !percent) return;

  wrap.classList.add("hidden");
  wrap.classList.remove("running", "success", "error");
  wrap.setAttribute("aria-hidden", "true");

  bar.style.width = "0%";
  percent.textContent = "0%";
  label.textContent = t("progressIdle");

  setPipelineProgressNote(null);
}

function copyText(value, successMessage) {
  if (!value) {
    setStatus(t("statusNothingToCopy"), "error");
    return;
  }

  navigator.clipboard.writeText(value)
    .then(() => setStatus(successMessage, "success"))
    .catch(err => setStatus(`${t("statusErrorPrefix")} ${err.message}`, "error"));
}

function setList(id, items, emptyText) {
  const el = document.getElementById(id);
  el.innerHTML = "";

  const safeItems = Array.isArray(items) ? items : [];
  if (!safeItems.length) {
    const li = document.createElement("li");
    li.textContent = emptyText;
    el.appendChild(li);
    return;
  }

  safeItems.forEach(item => {
    const li = document.createElement("li");
    li.textContent = String(item);
    el.appendChild(li);
  });
}

function clipText(value, maxLength = 220) {
  const text = String(value || "").replace(/\s+/g, " ").trim();
  if (!text) return "";
  if (text.length <= maxLength) return text;
  return `${text.slice(0, maxLength - 1)}…`;
}

function extractUrl(text) {
  const match = String(text || "").match(/https?:\/\/[^\s,\]]+/);
  return match ? match[0] : null;
}

function humanizeDiagnosticNote(note) {
  const raw = String(note || "").trim();
  if (!raw) return "";

  const isUk = getLang() === "uk";

  function mapValue(value) {
    const text = String(value ?? "").trim();
    if (!isUk || !text) return text;

    const valueMap = {
      accepted: "прийнято",
      rejected: "відхилено",
      selected_best_candidate: "обрано як найкращий кандидат",
      js_scanned_no_api: "у JS не знайдено API",
      None: "немає",
      none: "немає",
    };

    return valueMap[text] || text;
  }

  const words = {
    apiCandidate: isUk ? "Кандидат API" : "API candidate",
    bestApiCandidate: isUk ? "Найкращий кандидат API" : "Best API candidate",
    apiPromoted: isUk ? "API просунуто" : "API promoted",
    fieldMapping: isUk ? "Мапінг полів" : "Field mapping",
    embeddedJson: isUk ? "Виявлено embedded JSON" : "Embedded JSON detected",
    budgetHits: isUk ? "Спрацювали ліміти" : "Budget hits",
    adaptiveSwitch: isUk ? "Адаптивне перемикання runtime" : "Adaptive runtime switch",
    adaptiveRollback: isUk ? "Відкат адаптивного перемикання" : "Adaptive switch rollback",
    browserDiscovery: isUk ? "Мережеве виявлення в браузері" : "Browser network discovery found",
    verdict: isUk ? "вердикт" : "verdict",
    reason: isUk ? "причина" : "reason",
    status: isUk ? "статус" : "status",
  };

  if (raw.startsWith("API candidate #")) {
    const url = extractUrl(raw);
    const rejectMatch = raw.match(/reject_reason=([^,\]]+)/i);
    const verdictMatch = raw.match(/verdict=([^,\]]+)/i);
    const statusMatch = raw.match(/status=([^,\]]+)/i);

    const parts = [];
    if (verdictMatch?.[1]) parts.push(`${words.verdict}=${mapValue(verdictMatch[1])}`);
    if (rejectMatch?.[1]) parts.push(`${words.reason}=${mapValue(rejectMatch[1])}`);
    if (statusMatch?.[1]) parts.push(`${words.status}=${mapValue(statusMatch[1])}`);

    const suffix = parts.length ? ` — ${parts.join(", ")}` : "";
    return `${words.apiCandidate}: ${url || clipText(raw, 90)}${suffix}`;
  }

  if (raw.startsWith("API discovery best candidate:")) {
    const url = extractUrl(raw);
    return `${words.bestApiCandidate}: ${url || clipText(raw, 160)}`;
  }

  if (raw.startsWith("API discovery promoted runtime_mode=")) {
    return clipText(raw.replace("API discovery promoted ", `${words.apiPromoted}: `), 180);
  }

  if (raw.startsWith("API field maps resolved:")) {
    return clipText(raw.replace("API field maps resolved:", `${words.fieldMapping}:`), 180);
  }

  if (raw.startsWith("Embedded JSON detected")) {
    return clipText(raw.replace("Embedded JSON detected", words.embeddedJson), 180);
  }

  if (raw.startsWith("Budget hits:")) {
    return clipText(raw.replace("Budget hits:", `${words.budgetHits}:`), 180);
  }

  if (raw.startsWith("Adaptive runtime switch:")) {
    return clipText(raw.replace("Adaptive runtime switch:", `${words.adaptiveSwitch}:`), 180);
  }

  if (raw.startsWith("Adaptive switch rollback:")) {
    return clipText(raw.replace("Adaptive switch rollback:", `${words.adaptiveRollback}:`), 180);
  }

  if (raw.startsWith("Browser network discovery found")) {
    return clipText(raw.replace("Browser network discovery found", words.browserDiscovery), 180);
  }

  return clipText(raw, 180);
}

function summarizeDiagnostics(notes) {
  const safeNotes = Array.isArray(notes) ? notes : [];
  const top = safeNotes.slice(0, 4).map(humanizeDiagnosticNote).filter(Boolean);

  if (safeNotes.length > 4) {
    top.push(`+${safeNotes.length - 4} ${t("labelMoreNotes")}`);
  }

  return top;
}

function buildSelfHealingItems(selfHealing) {
  const hits = selfHealing?.failure_memory_hits ?? 0;
  const actions = selfHealing?.recovery_actions ?? 0;
  const currentFailure = selfHealing?.current_run_failure_kind || "";

  if (!hits && !actions && !currentFailure) {
    return [t("noSelfHealingInfo")];
  }

  return [
    `${t("labelHits")}: ${hits}`,
    `${t("labelRecoveryActions")}: ${actions}`,
    `${t("labelCurrentFailure")}: ${currentFailure || t("none")}`
  ];
}

function buildAbortItems(data, warningsCount, errorsCount) {
  const items = [];

  if (data.abort_reason) {
    items.push(`${t("labelAbortReason")}: ${data.abort_reason}`);
  }

  if (data.timed_out_stage) {
    items.push(`${t("labelTimedOutStage")}: ${data.timed_out_stage}`);
  }

  if (!items.length && !warningsCount && !errorsCount) {
    return [t("noAbortInfo")];
  }

  items.push(`${t("labelWarningsCount")}: ${warningsCount}`);
  items.push(`${t("labelErrorsCount")}: ${errorsCount}`);

  return items;
}

function renderRecoveryArtifacts(items) {
  const wrap = document.getElementById("recoveryArtifactsWrap");
  wrap.innerHTML = "";

  const artifacts = Array.isArray(items) ? items : [];
  if (!artifacts.length) {
    wrap.innerHTML = `<div class="empty-state small">${t("noRecoveryArtifacts")}</div>`;
    return;
  }

  artifacts.forEach(item => {
    const card = document.createElement("div");
    card.className = "target-card";

    const signalsText = Array.isArray(item.signals) && item.signals.length
      ? item.signals.slice(0, 3).join(" · ")
      : t("none");

    const notesText = Array.isArray(item.notes) && item.notes.length
      ? item.notes.slice(0, 2).map(x => clipText(x, 100)).join(" · ")
      : t("none");

    card.innerHTML = `
      <div class="target-title">${item.failure_kind || t("notAvailable")}</div>
      <div class="target-meta">
        <strong>${t("labelDomain")}:</strong> ${item.domain || t("notAvailable")}
      </div>
      <div class="target-badges">
        <span class="badge">${t("labelRuntime")}: ${item.runtime_mode || t("runtimeUnknown")}</span>
        <span class="badge">${t("labelTraversal")}: ${item.traversal_mode || t("none")}</span>
      </div>
      <div class="target-meta"><strong>${t("artifactSignals")}:</strong> ${signalsText}</div>
      <div class="target-meta"><strong>${t("artifactNotes")}:</strong> ${notesText}</div>
    `;

    wrap.appendChild(card);
  });
}

function humanizeCopilotAction(action) {
  const normalized = String(action || "").trim();

  const dictionary = {
    en: {
      inspect_timeout_and_retry_with_quick_or_narrower_scope:
        "Inspect timeout details, then retry with quick scope or a narrower payload.",
      inspect_recovery_artifacts_then_retry:
        "Inspect recovery artifacts first, then retry.",
      review_site_fit_or_runtime_constraints_before_retry:
        "Review site fit or runtime constraints before retrying.",  
      retry_after_narrowing_fields_or_reducing_scope:
        "Retry after narrowing fields or reducing scope.",
      result_is_valid_but_capped_consider_full_or_split_strategy:
        "Result is usable but capped by budgets. Consider a fuller or split execution strategy.",
      prefer_api_path_for_retry:
        "Prefer the API-oriented path for retry.",
      narrow_long_text_fields_or_review_detail_extraction:
        "Trim long-text fields or review detail-page extraction.",
      review_final_runtime_bias_and_retry_conservatively:
        "Review the final runtime bias and retry conservatively.",
      accept_result_and_continue:
        "Accept the current result and continue."
    },
    uk: {
      inspect_timeout_and_retry_with_quick_or_narrower_scope:
        "Перевір таймаут і повтори запуск із quick scope або вужчим payload.",
      inspect_recovery_artifacts_then_retry:
        "Спочатку переглянь recovery artifacts, потім повторюй запуск.",
      review_site_fit_or_runtime_constraints_before_retry:
        "Спочатку перевір site-fit або runtime-обмеження, а вже потім повторюй запуск.",  
      retry_after_narrowing_fields_or_reducing_scope:
        "Повтори запуск після звуження полів або зменшення scope.",
      result_is_valid_but_capped_consider_full_or_split_strategy:
        "Результат придатний, але вперся в бюджети. Подумай про ширший або розбитий запуск.",
      prefer_api_path_for_retry:
        "Для повтору краще зберегти API-орієнтований шлях.",
      narrow_long_text_fields_or_review_detail_extraction:
        "Прибери long-text поля або переглянь detail extraction.",
      review_final_runtime_bias_and_retry_conservatively:
        "Переглянь фінальний runtime і повторюй запуск обережно.",
      accept_result_and_continue:
        "Прийми поточний результат і рухайся далі."
    },
    de: {
      inspect_timeout_and_retry_with_quick_or_narrower_scope:
        "Timeout prüfen und dann mit Quick-Scope oder engerem Payload erneut starten.",
      inspect_recovery_artifacts_then_retry:
        "Zuerst Recovery-Artefakte prüfen, dann erneut starten.",
      review_site_fit_or_runtime_constraints_before_retry:
        "Zuerst Site-Fit oder Runtime-Beschränkungen prüfen und erst dann erneut starten.",  
      retry_after_narrowing_fields_or_reducing_scope:
        "Nach engerer Feldauswahl oder kleinerem Scope erneut starten.",
      result_is_valid_but_capped_consider_full_or_split_strategy:
        "Das Ergebnis ist brauchbar, aber durch Budgets begrenzt. Erwäge eine breitere oder aufgeteilte Strategie.",
      prefer_api_path_for_retry:
        "Für den Retry sollte der API-Pfad bevorzugt werden.",
      narrow_long_text_fields_or_review_detail_extraction:
        "Long-Text-Felder reduzieren oder die Detail-Extraktion prüfen.",
      review_final_runtime_bias_and_retry_conservatively:
        "Die finale Runtime-Entscheidung prüfen und vorsichtig erneut starten.",
      accept_result_and_continue:
        "Aktuelles Ergebnis akzeptieren und fortfahren."
    }
  };

  const lang = getLang();
  return (dictionary[lang] || dictionary.en)[normalized] || normalized.replace(/_/g, " ");
}

function humanizeCopilotRetryProfile(profile) {
  const normalized = String(profile || "").trim();

  const dictionary = {
    en: {
      same_as_input: "Same as input",
      safer_retry: "Safer retry",
      narrowed_fields_retry: "Narrowed fields retry",
      keep_api_bias: "Keep API bias",
      scope_down_for_timeout: "Scope down for timeout",
      split_strategy_hint_for_budget_cap: "Split strategy for budget cap"
    },
    uk: {
      same_as_input: "Без змін до payload",
      safer_retry: "Обережніший retry",
      narrowed_fields_retry: "Retry зі звуженими полями",
      keep_api_bias: "Зберегти API-орієнтацію",
      scope_down_for_timeout: "Звузити scope через таймаут",
      split_strategy_hint_for_budget_cap: "Розбити стратегію через budget cap"
    },
    de: {
      same_as_input: "Wie Eingabe",
      safer_retry: "Sichererer Retry",
      narrowed_fields_retry: "Retry mit engeren Feldern",
      keep_api_bias: "API-Bias beibehalten",
      scope_down_for_timeout: "Scope wegen Timeout verkleinern",
      split_strategy_hint_for_budget_cap: "Strategie wegen Budget-Grenze aufteilen"
    }
  };

  const lang = getLang();
  return (dictionary[lang] || dictionary.en)[normalized] || normalized.replace(/_/g, " ");
}

function formatCopilotSuggestedPayload(payload) {
  if (!payload || typeof payload !== "object") {
    return "";
  }

  const lines = [];

  const retryProfile = String(payload.retry_profile || "").trim();
  const retryHint = String(payload.retry_hint || "").trim();
  const runScope = String(payload.run_scope || "").trim();
  const outputFormat = String(payload.output_format || "").trim();
  const desiredFields = Array.isArray(payload.desired_fields) ? payload.desired_fields : [];
  const targets = Array.isArray(payload.targets) ? payload.targets : [];

  if (retryProfile) {
    lines.push(`Retry profile: ${humanizeCopilotRetryProfile(retryProfile)}`);
  }

  if (retryHint) {
    lines.push(`Retry hint: ${retryHint}`);
  }

  if (runScope) {
    lines.push(`${t("labelScope")}: ${runScope}`);
  }

  if (outputFormat) {
    lines.push(`${t("labelFormat")}: ${outputFormat}`);
  }

  if (desiredFields.length) {
    lines.push(`${t("labelFields")}: ${desiredFields.join(", ")}`);
  } else {
    lines.push(`${t("labelFields")}: ${t("none")}`);
  }

  if (targets.length) {
    lines.push(`${t("labelTargets")}:`);
    targets.forEach((target) => {
      lines.push(`- ${target}`);
    });
  } else {
    lines.push(`${t("labelTargets")}: ${t("none")}`);
  }

  return lines.join("\n");
}

function showCopilotPlaceholder(message, clearMemory = false) {
  const empty = document.getElementById("copilotEmptyState");
  const wrap = document.getElementById("copilotWrap");
  const btn = document.getElementById("applyCopilotBtn");
  const summary = document.getElementById("copilotSummaryText");
  const action = document.getElementById("copilotActionText");
  const payloadBox = document.getElementById("copilotSuggestedPayloadBox");

  if (empty) {
    empty.classList.remove("hidden");
    empty.textContent = message || t("copilotEmptyState");
  }

  if (wrap) {
    wrap.classList.add("hidden");
  }

  if (summary) summary.textContent = "";
  if (action) action.textContent = "";
  if (payloadBox) payloadBox.textContent = "";

  setList("copilotFindingsList", [], t("noCopilotFindings"));
  setList("copilotNotesList", [], t("noCopilotNotes"));

  if (btn) {
    btn.classList.add("hidden");
  }

  if (clearMemory) {
    window.__lastCopilotResponse = null;
    window.__lastCopilotSuggestedPayload = null;
  }
}

function resetCopilotPanel(clearMemory = true) {
  showCopilotPlaceholder(t("copilotEmptyState"), clearMemory);
}

function renderCopilotResult(data) {
  if (!data || data.status !== "ok") {
    showCopilotPlaceholder(t("copilotRequestFailed"), false);
    return;
  }

  window.__lastCopilotResponse = JSON.parse(JSON.stringify(data));

  const empty = document.getElementById("copilotEmptyState");
  const wrap = document.getElementById("copilotWrap");
  const btn = document.getElementById("applyCopilotBtn");
  const summary = document.getElementById("copilotSummaryText");
  const action = document.getElementById("copilotActionText");
  const payloadBox = document.getElementById("copilotSuggestedPayloadBox");

  if (empty) empty.classList.add("hidden");
  if (wrap) wrap.classList.remove("hidden");

  if (summary) {
    summary.textContent = data.summary || t("notAvailable");
  }

  if (action) {
    action.textContent = humanizeCopilotAction(data.recommended_action || "");
  }

  const findings = Array.isArray(data.top_findings)
    ? data.top_findings.map((item) => {
        const title = String(item?.title || "").trim();
        const explanation = String(item?.explanation || "").trim();
        const evidence = Array.isArray(item?.evidence) && item.evidence.length
          ? ` — ${item.evidence.slice(0, 2).join(" · ")}`
          : "";
        return title && explanation
          ? `${title}: ${explanation}${evidence}`
          : title || explanation || "";
      }).filter(Boolean)
    : [];

  const notes = Array.isArray(data.operator_notes)
    ? data.operator_notes.map(x => String(x || "").trim()).filter(Boolean)
    : [];

  setList("copilotFindingsList", findings, t("noCopilotFindings"));
  setList("copilotNotesList", notes, t("noCopilotNotes"));

  const suggestedPayload = (
    data.suggested_retry_payload &&
    typeof data.suggested_retry_payload === "object"
  )
    ? data.suggested_retry_payload
    : null;

  if (payloadBox) {
    payloadBox.textContent = suggestedPayload
      ? formatCopilotSuggestedPayload(suggestedPayload)
      : "";
  }

  if (suggestedPayload) {
    window.__lastCopilotSuggestedPayload = JSON.parse(JSON.stringify(suggestedPayload));
    if (btn) btn.classList.remove("hidden");
  } else {
    window.__lastCopilotSuggestedPayload = null;
    if (btn) btn.classList.add("hidden");
  }
}

function applyCopilotSuggestedPayload(payload) {
  if (!payload || typeof payload !== "object") {
    setStatus(t("copilotRequestFailed"), "error");
    return;
  }

  document.getElementById("task_text").value = String(payload.task_text || "");
  document.getElementById("targets").value = Array.isArray(payload.targets)
    ? payload.targets.join("\n")
    : "";
  document.getElementById("desired_fields").value = Array.isArray(payload.desired_fields)
    ? payload.desired_fields.join(", ")
    : "";
  document.getElementById("output_format").value = String(payload.output_format || "json");
  document.getElementById("run_scope").value = String(payload.run_scope || "standard");

  markPresetAsManual();
  refreshRunScopeHint();
  setStatus(t("copilotSuggestionApplied"), "success");
}

async function requestCopilotAnalysis(resultData) {
  if (!window.__lastPayload || !resultData) {
    showCopilotPlaceholder(t("copilotRequestFailed"), true);
    return;
  }

  showCopilotPlaceholder(t("copilotLoadingState"), false);

  try {
    const historyContext = await loadCopilotHistoryContext(resultData);

    const res = await fetch("/pipeline/copilot", {
      method: "POST",
      headers: {
        "Content-Type": "application/json"
      },
      body: JSON.stringify({
        request: clonePayload(window.__lastPayload),
        pipeline_result: resultData,
        history_context: historyContext,
        mode: "post_run_analysis",
        lang: getLang()
      })
    });

    const data = await res.json();

    if (!res.ok) {
      showCopilotPlaceholder(t("copilotRequestFailed"), false);
      return;
    }

    renderCopilotResult(data);
  } catch (err) {
    showCopilotPlaceholder(t("copilotRequestFailed"), false);
  }
}

function renderResult(data) {
  window.__lastResultData = JSON.parse(JSON.stringify(data));

  document.getElementById("emptyState").classList.add("hidden");
  document.getElementById("resultWrap").classList.remove("hidden");

  function humanizeStrategyReason(reason) {
    const raw = String(reason || "").trim();
    if (!raw) return t("notAvailable");

    if (getLang() !== "uk") {
      return clipText(raw, 140);
    }

    if (raw.startsWith("Selected by strategy mini-trial.")) {
      const qualityMatch = raw.match(/quality_score=([0-9.]+)/);
      const coverageMatch = raw.match(/required_coverage=([0-9.]+)/);
      const recordsMatch = raw.match(/cleaned_records=([0-9.]+)/);

      const parts = [];
      if (qualityMatch?.[1]) parts.push(`оцінка якості: ${qualityMatch[1]}`);
      if (coverageMatch?.[1]) parts.push(`покриття обов’язкових полів: ${coverageMatch[1]}`);
      if (recordsMatch?.[1]) parts.push(`очищених записів: ${recordsMatch[1]}`);

      const humanized = parts.length
        ? `Обрано за результатом міні-перевірки стратегії — ${parts.join(", ")}.`
        : "Обрано за результатом міні-перевірки стратегії.";

      return clipText(humanized, 140);
    }

    return clipText(raw, 140);
  }

  const pipelineRunId = data.pipeline_run_id || "—";
  const runId = data.run_id ?? "—";
  const taskType = data.task_type || t("notAvailable");

  const strategyDecision = data.strategy_decision || null;
  const qualityReport = data.quality_report || {};
  const stats = data.stats || {};
  const exportInfo = data.export || {};
  const diagnosticsNotes = Array.isArray(data.diagnostics_notes) ? data.diagnostics_notes : [];
  const selfHealing = data.self_healing || {};
  const recoveryArtifacts = Array.isArray(data.recovery_artifacts) ? data.recovery_artifacts : [];
  const errors = Array.isArray(data.errors) ? data.errors : [];
  const warnings = Array.isArray(data.warnings) ? data.warnings : [];

  const outputRecords = qualityReport.output_records ?? 0;
  const pagesFetched = stats.pages_fetched ?? 0;
  const diagnosticsCount = diagnosticsNotes.length;
  const errorsCount = Math.max(errors.length, stats.errors_count ?? 0, data.errors_count ?? 0);
  const warningsCount = Math.max(warnings.length, data.warnings_count ?? 0);

  const lastMeta = window.__lastRunMeta || {};
  const requestedScope = getRunScopeHumanLabel(lastMeta.requested_scope || window.__lastPayload?.run_scope || "standard");
  const requestedTargetsCount = lastMeta.requested_targets_count ?? (Array.isArray(window.__lastPayload?.targets) ? window.__lastPayload.targets.length : 0);
  const requestedFieldsCount = lastMeta.requested_fields_count ?? (Array.isArray(window.__lastPayload?.desired_fields) ? window.__lastPayload.desired_fields.length : 0);

  document.getElementById("runSummaryTitle").textContent =
    data.status === "error" ? t("statusRunError") : t("runSummaryTitle");

  document.getElementById("runSummaryText").textContent =
    `${t("labelPipelineRunId")}: ${pipelineRunId} · ${t("labelRunId")}: ${runId}`;

  const runtimePlan = strategyDecision?.chosen_runtime_mode || data.final_runtime_mode || t("runtimeUnknown");
  document.getElementById("runMetaText").textContent =
    `${t("labelTaskType")}: ${taskType} · ${t("labelRuntimePlan")}: ${runtimePlan} · ${t("labelScope")}: ${requestedScope} · ${t("labelTargets")}: ${requestedTargetsCount} · ${t("labelFields")}: ${requestedFieldsCount} · ${t("labelWarningsCount")}: ${warningsCount} · ${t("labelErrorsCount")}: ${errorsCount}`;

  const runnerPill = document.getElementById("runnerStatusPill");
  runnerPill.textContent = `${t("runnerPillPrefix")}: ${data.runner_status || "—"}`;
  runnerPill.className = `pill run-pill run-${data.runner_status || "unknown"}`;

  const cleanerPill = document.getElementById("cleanerStatusPill");
  cleanerPill.textContent = `${t("cleanerPillPrefix")}: ${data.cleaner_status || "—"}`;
  cleanerPill.className = `pill clean-pill clean-${data.cleaner_status || "unknown"}`;

  const apiPlanPill = document.getElementById("apiPlanPill");
  apiPlanPill.textContent = `${t("apiPlanOn")}: ${data.has_api_plan ? t("apiPlanYes") : t("apiPlanNo")}`;

  document.getElementById("outputRecordsValue").textContent = String(outputRecords);
  document.getElementById("pagesFetchedValue").textContent = String(pagesFetched);
  document.getElementById("diagnosticsCountValue").textContent = String(diagnosticsCount);
  document.getElementById("errorsValue").textContent = String(errorsCount);

  const exportInfoItems = [
    `${t("labelFormat")}: ${exportInfo.format || "—"}`,
    `${t("labelFilename")}: ${exportInfo.filename || "—"}`,
    `${t("labelPath")}: ${clipText(exportInfo.file_path || "—", 90)}`
  ];
  setList("exportInfoList", exportInfoItems, t("notAvailable"));

  const strategyItems = strategyDecision
    ? [
        `${t("labelChosenStrategy")}: ${strategyDecision.chosen_strategy || "—"}`,
        `${t("labelChosenRuntime")}: ${strategyDecision.chosen_runtime_mode || "—"}`,
        `${t("labelReason")}: ${humanizeStrategyReason(strategyDecision.reason || "—")}`
      ]
    : [t("notAvailable")];
  setList("strategyInfoList", strategyItems, t("notAvailable"));

  setList("diagnosticsList", summarizeDiagnostics(diagnosticsNotes), t("noDiagnostics"));
  setList("selfHealingList", buildSelfHealingItems(selfHealing), t("noSelfHealingInfo"));
  setList("abortInfoList", buildAbortItems(data, warningsCount, errorsCount), t("noAbortInfo"));

  const qualityItems = [
    `${t("outputRecordsCardLabel")}: ${outputRecords}`,
    `${t("labelAvgCompleteness")}: ${qualityReport.average_record_completeness ?? 0}`,
    `${t("labelMinThreshold")}: ${qualityReport.minimum_record_completeness_threshold ?? 0}`,
    `${t("labelRejectedLowCompleteness")}: ${qualityReport.rejected_low_completeness_records ?? 0}`,
    `${t("labelRejectedBadDescription")}: ${qualityReport.rejected_bad_description_records ?? 0}`,
    `${t("labelWeakDescriptions")}: ${qualityReport.weak_description_records ?? 0}`
  ];
  setList("qualityInfoList", qualityItems, t("notAvailable"));

  renderRecoveryArtifacts(recoveryArtifacts);

  const previewRecords = Array.isArray(exportInfo.preview_records) ? exportInfo.preview_records.slice(0, 3) : [];
  document.getElementById("previewRecordsBox").textContent = previewRecords.length
    ? JSON.stringify(previewRecords, null, 2)
    : t("noPreviewRecords");

  document.getElementById("rawJson").textContent = JSON.stringify(data, null, 2);

  const downloadBtn = document.getElementById("downloadExportBtn");
  if (exportInfo.filename) {
    downloadBtn.href = `/download/${encodeURIComponent(exportInfo.filename)}`;
    downloadBtn.classList.remove("hidden");
  } else {
    downloadBtn.href = "#";
    downloadBtn.classList.add("hidden");
  }

  const openRunBtn = document.getElementById("openRunBtn");
  if (data.run_id) {
    openRunBtn.href = `/pipeline-history-view/${data.run_id}`;
    openRunBtn.classList.remove("hidden");
    openRunBtn.textContent = t("openRunBtn");
  } else {
    openRunBtn.href = "#";
    openRunBtn.classList.add("hidden");
  }

  document.getElementById("copyJsonBtn").disabled = false;
  window.__lastJson = JSON.stringify(data, null, 2);
  syncRetryButton(false, "primary");
}

function buildPipelinePayload() {
  return {
    task_text: document.getElementById("task_text").value.trim(),
    targets: parseTargets(document.getElementById("targets").value),
    desired_fields: parseFields(document.getElementById("desired_fields").value),
    output_format: document.getElementById("output_format").value,
    run_scope: document.getElementById("run_scope").value || "standard"
  };
}

function clonePayload(payload) {
  return JSON.parse(JSON.stringify(payload));
}

function getCopilotHistoryCacheKey(resultData) {
  const currentRunId = Number(resultData?.run_id || 0);
  const currentDomain = getPrimaryTargetDomain(window.__lastPayload || {});
  return `${currentRunId || "no-run"}::${currentDomain || "no-domain"}`;
}

function getPrimaryTargetDomain(payload) {
  const targets = Array.isArray(payload?.targets) ? payload.targets : [];
  const first = String(targets[0] || "").trim();

  if (!first) return "";

  try {
    return new URL(first).hostname.replace(/^www\./, "").toLowerCase();
  } catch (_) {
    return first.replace(/^https?:\/\//i, "").replace(/^www\./i, "").split("/")[0].toLowerCase();
  }
}

function normalizeCopilotHistoryDetail(detail) {
  if (!detail || detail.status !== "ok") {
    return null;
  }

  return {
    run_id: detail.run_id,
    task_type: detail.task_type || "",
    runner_status: detail.runner_status || "",
    cleaner_status: detail.cleaner_status || "",
    final_runtime_mode: detail.final_runtime_mode || "",
    quality_report: detail.quality_report || {},
    strategy_decision: detail.strategy_decision || {},
    diagnostics_notes: Array.isArray(detail.diagnostics_notes) ? detail.diagnostics_notes : [],
    recovery_artifacts: Array.isArray(detail.recovery_artifacts) ? detail.recovery_artifacts : [],
    abort_reason: detail.abort_reason || "",
    timed_out_stage: detail.timed_out_stage || "",
    has_api_plan: Boolean(detail.has_api_plan),
    request: detail.request || {}
  };
}

async function loadCopilotHistoryContext(resultData) {
  const cacheKey = getCopilotHistoryCacheKey(resultData);

  if (!window.__copilotHistoryCache) {
    window.__copilotHistoryCache = {};
  }

  if (window.__copilotHistoryCache[cacheKey]) {
    return clonePayload(window.__copilotHistoryCache[cacheKey]);
  }

  const currentRunId = Number(resultData?.run_id || 0);
  const currentDomain = getPrimaryTargetDomain(window.__lastPayload || {});
  const currentTaskType = String(resultData?.task_type || "").trim();
  const historyContext = [];

  try {
    const historyRes = await fetch("/pipeline/history?limit=10");
    if (!historyRes.ok) {
      window.__copilotHistoryCache[cacheKey] = [];
      return [];
    }

    const historyData = await historyRes.json();
    const items = Array.isArray(historyData?.items) ? historyData.items : [];

    const candidateIds = [];
    for (const item of items) {
      const runId = Number(item?.run_id ?? item?.id ?? 0);
      if (!runId || runId === currentRunId) continue;
      if (!candidateIds.includes(runId)) {
        candidateIds.push(runId);
      }
      if (candidateIds.length >= 6) break;
    }

    const detailResults = await Promise.allSettled(
      candidateIds.map(async (runId) => {
        const detailRes = await fetch(`/pipeline/history/${runId}`);
        if (!detailRes.ok) return null;
        const detailData = await detailRes.json();
        return normalizeCopilotHistoryDetail(detailData);
      })
    );

    for (const result of detailResults) {
      if (result.status !== "fulfilled") continue;

      const normalized = result.value;
      if (!normalized) continue;

      const historyDomain = getPrimaryTargetDomain(normalized.request || {});
      const historyTaskType = String(normalized.task_type || "").trim();

      if (currentDomain && historyDomain && historyDomain !== currentDomain) {
        continue;
      }

      if (currentTaskType && historyTaskType && historyTaskType !== currentTaskType) {
        continue;
      }

      historyContext.push(normalized);

      if (historyContext.length >= 4) {
        break;
      }
    }
  } catch (_) {
    window.__copilotHistoryCache[cacheKey] = [];
    return [];
  }

  window.__copilotHistoryCache[cacheKey] = clonePayload(historyContext);
  return clonePayload(historyContext);
}

function getRunScopeHumanLabel(scope) {
  const normalized = String(scope || "standard").trim().toLowerCase();
  const lang = getLang();

  const labels = {
    en: {
      quick: "quick · short diagnostic run",
      standard: "standard · balanced run",
      full: "full · wider run, still budget-limited"
    },
    uk: {
      quick: "quick · короткий діагностичний запуск",
      standard: "standard · збалансований запуск",
      full: "full · ширший запуск, але все одно з лімітами"
    },
    de: {
      quick: "quick · kurzer Diagnoselauf",
      standard: "standard · ausgewogener Lauf",
      full: "full · breiterer Lauf, aber weiter budgetbegrenzt"
    }
  };

  const dictionary = labels[lang] || labels.en;
  return dictionary[normalized] || dictionary.standard;
}

function syncRetryButton(isRunning = false, trigger = "primary") {
  const retryBtn = document.getElementById("retryLastBtn");
  const runBtn = document.getElementById("runPipelineBtn");

  window.__runUiState = {
    isRunning: Boolean(isRunning),
    trigger: trigger || "primary"
  };

  if (runBtn) {
    runBtn.disabled = isRunning;
    runBtn.textContent = isRunning && trigger === "primary"
      ? t("runPipelineBtnLoading")
      : t("runPipelineBtn");
  }

  if (!retryBtn) return;

  const hasPayload = !!window.__lastPayload;
  retryBtn.classList.toggle("hidden", !hasPayload);
  retryBtn.disabled = isRunning || !hasPayload;
  retryBtn.textContent = isRunning && trigger === "retry"
    ? t("retryLastBtnLoading")
    : t("retryLastBtn");
}

async function runPipelineWithPayload(payload, options = {}) {
  const trigger = options.trigger || "primary";

  clearStatus();

  if (!payload.task_text) {
    setStatus(t("statusTaskTextRequired"), "error");
    return;
  }

  window.__lastPayload = clonePayload(payload);

  document.getElementById("copyJsonBtn").disabled = true;
  document.getElementById("openRunBtn").classList.add("hidden");
  document.getElementById("downloadExportBtn").classList.add("hidden");

  showCopilotPlaceholder(t("copilotLoadingState"), true);
  syncRetryButton(true, trigger);

  if (trigger === "retry") {
    const scopeLabel = getRunScopeHumanLabel(payload.run_scope);
    const lang = getLang();

    const retryMessage =
      lang === "uk"
        ? `Повторний запуск: повторно надсилаю останній payload (${scopeLabel}).`
        : lang === "de"
          ? `Erneuter Start: letzter Payload wird erneut gesendet (${scopeLabel}).`
          : `Retry: resubmitting the last payload (${scopeLabel}).`;

    setStatus(retryMessage, "success");
  }

  try {
    startPipelineProgress();
    updatePipelineProgress(14, "progressSending", "running");

    const res = await fetch("/pipeline/run", {
      method: "POST",
      headers: {
        "Content-Type": "application/json"
      },
      body: JSON.stringify(payload)
    });

    const data = await res.json();
    updatePipelineProgress(82, "progressResponseReceived", "running");

    if (!res.ok) {
      finishPipelineProgress(false);
      showCopilotPlaceholder(t("copilotRequestFailed"), true);
      setStatus(data.message || t("statusRequestFailed"), "error");
      return;
    }

    updatePipelineProgress(94, "progressRendering", "running");

    window.__lastRunMeta = {
      trigger,
      requested_scope: payload.run_scope || "standard",
      requested_output_format: payload.output_format || "json",
      requested_targets_count: Array.isArray(payload.targets) ? payload.targets.length : 0,
      requested_fields_count: Array.isArray(payload.desired_fields) ? payload.desired_fields.length : 0
    };

    renderResult(data);
    await requestCopilotAnalysis(data);

    if (data.status === "error") {
      finishPipelineProgress(false);
      setStatus(t("statusRunError"), "error");
      return;
    }

    finishPipelineProgress(true);

    const suffix = data.run_id ? ` #${data.run_id}` : "";
    setStatus(`${t("statusRunCompleted")}${suffix}`, "success");
  } catch (err) {
    finishPipelineProgress(false);
    showCopilotPlaceholder(t("copilotRequestFailed"), true);
    setStatus(`${t("statusErrorPrefix")} ${err.message}`, "error");
  } finally {
    syncRetryButton(false, "primary");
  }
}

async function runPipeline() {
  const payload = buildPipelinePayload();
  await runPipelineWithPayload(payload, { trigger: "primary" });
}

async function retryLastRun() {
  if (!window.__lastPayload) {
    setStatus(t("statusNothingToRetry"), "error");
    return;
  }

  const payload = clonePayload(window.__lastPayload);

  if (!payload.run_scope) {
    payload.run_scope = "standard";
  }

  await runPipelineWithPayload(payload, { trigger: "retry" });
}

function applyPreset(presetKey) {
  const normalizedKey = PRESETS[presetKey] ? presetKey : "books_standard";
  const preset = PRESETS[normalizedKey];
  if (!preset) return;

  const presetSelect = document.getElementById("preset_key");
  if (presetSelect) {
    presetSelect.value = normalizedKey;
  }

  document.getElementById("task_text").value = preset.task_text;
  document.getElementById("targets").value = preset.targets;
  document.getElementById("desired_fields").value = preset.desired_fields;
  document.getElementById("output_format").value = preset.output_format;
  document.getElementById("run_scope").value = preset.run_scope || "standard";

  refreshRunScopeHint();
  clearStatus();
}

function loadSample() {
  const presetSelect = document.getElementById("preset_key");
  const currentKey = presetSelect ? String(presetSelect.value || "").trim() : "";
  const presetKey = currentKey && currentKey !== "__manual__"
    ? currentKey
    : "books_standard";

  applyPreset(presetKey);
}

function markPresetAsManual() {
  const presetSelect = document.getElementById("preset_key");
  if (!presetSelect) return;

  if (presetSelect.value !== "__manual__") {
    presetSelect.value = "__manual__";
  }
}

function clearForm() {
  document.getElementById("task_text").value = "";
  document.getElementById("targets").value = "";
  document.getElementById("desired_fields").value = "";
  document.getElementById("output_format").value = "csv";
  document.getElementById("run_scope").value = "standard";

  const presetSelect = document.getElementById("preset_key");
  if (presetSelect) {
    presetSelect.value = "__manual__";
  }

  refreshRunScopeHint();

  document.getElementById("resultWrap").classList.add("hidden");
  document.getElementById("emptyState").classList.remove("hidden");
  document.getElementById("copyJsonBtn").disabled = true;
  document.getElementById("openRunBtn").classList.add("hidden");
  document.getElementById("downloadExportBtn").classList.add("hidden");
  document.getElementById("rawJson").textContent = "";
  document.getElementById("previewRecordsBox").textContent = "";
  document.getElementById("recoveryArtifactsWrap").innerHTML = "";

  window.__lastJson = "";
  window.__lastPayload = null;
  window.__lastRunMeta = null;
  window.__lastResultData = null;
  window.__lastCopilotResponse = null;
  window.__lastCopilotSuggestedPayload = null;

  resetCopilotPanel(true);
  syncRetryButton(false, "primary");
  resetPipelineProgress();
  clearStatus();
}

function renderPresetOptions() {
  const select = document.getElementById("preset_key");
  if (!select) return;

  const currentValue = select.value || "__manual__";
  select.innerHTML = "";

  const manualOption = document.createElement("option");
  manualOption.value = "__manual__";
  manualOption.textContent = t("manualPreset");
  select.appendChild(manualOption);

  Object.entries(PRESETS).forEach(([key, preset]) => {
    const option = document.createElement("option");
    option.value = key;
    option.textContent = t(preset.labelKey);
    select.appendChild(option);
  });

  if (currentValue === "__manual__") {
    select.value = "__manual__";
  } else {
    select.value = PRESETS[currentValue] ? currentValue : "__manual__";
  }
}

function applyTranslations() {
  document.documentElement.lang = getLang();

  const map = {
    appTitle: "appTitle",
    appSubtitle: "appSubtitle",
    navNewRun: "navNewRun",
    navHistory: "navHistory",
    navApiDocs: "navApiDocs",

    clientBriefTitle: "clientBriefTitle",
    taskTextLabel: "taskTextLabel",
    targetUrlsLabel: "targetUrlsLabel",
    desiredFieldsLabel: "desiredFieldsLabel",
    outputFormatLabel: "outputFormatLabel",
    runScopeLabel: "runScopeLabel",
    presetLabel: "presetLabel",

    runPipelineBtn: "runPipelineBtn",
    fillSampleBtn: "fillSampleBtn",
    clearBtn: "clearBtn",

    pipelineResultTitle: "pipelineResultTitle",
    copyJsonBtn: "copyJsonBtn",
    retryLastBtn: "retryLastBtn",
    downloadExportBtn: "downloadExportBtn",
    emptyStateTitle: "emptyStateTitle",
    emptyStateText: "emptyStateText",

    runSummaryTitle: "runSummaryTitle",
    outputRecordsCardLabel: "outputRecordsCardLabel",
    pagesFetchedCardLabel: "pagesFetchedCardLabel",
    diagnosticsCountCardLabel: "diagnosticsCountCardLabel",
    errorsCardLabel: "errorsCardLabel",

    exportTitle: "exportTitle",
    strategyTitle: "strategyTitle",
    diagnosticsTitle: "diagnosticsTitle",
    selfHealingTitle: "selfHealingTitle",
    abortTitle: "abortTitle",
    qualityTitle: "qualityTitle",
    recoveryArtifactsTitle: "recoveryArtifactsTitle",
    previewRecordsTitle: "previewRecordsTitle",
    rawJsonTitle: "rawJsonTitle",
    copilotTitle: "copilotTitle",
    copilotSubtitle: "copilotSubtitle",
    copilotSummaryTitle: "copilotSummaryTitle",
    copilotActionTitle: "copilotActionTitle",
    copilotFindingsTitle: "copilotFindingsTitle",
    copilotSuggestedPayloadTitle: "copilotSuggestedPayloadTitle",
    copilotNotesTitle: "copilotNotesTitle",
    applyCopilotBtn: "applyCopilotBtn"
  };

  Object.entries(map).forEach(([id, key]) => {
    const el = document.getElementById(id);
    if (el) {
      el.textContent = t(key);
    }
  });

  const taskText = document.getElementById("task_text");
  if (taskText) taskText.placeholder = t("taskTextPlaceholder");

  const targets = document.getElementById("targets");
  if (targets) targets.placeholder = t("targetsPlaceholder");

  renderPresetOptions();

    const retryLastBtn = document.getElementById("retryLastBtn");
  if (retryLastBtn && !retryLastBtn.classList.contains("hidden")) {
    retryLastBtn.textContent = t("retryLastBtn");
  }

  const openRunBtn = document.getElementById("openRunBtn");
  if (openRunBtn && !openRunBtn.classList.contains("hidden")) {
    openRunBtn.textContent = t("openRunBtn");
  }

  const copilotEmptyState = document.getElementById("copilotEmptyState");
  const copilotWrap = document.getElementById("copilotWrap");
  if (
    copilotEmptyState &&
    copilotWrap &&
    copilotWrap.classList.contains("hidden") &&
    !window.__lastCopilotResponse
  ) {
    const currentText = String(copilotEmptyState.textContent || "").trim();

    if (
      currentText === I18N.en.copilotEmptyState ||
      currentText === I18N.uk.copilotEmptyState ||
      currentText === I18N.de.copilotEmptyState
    ) {
      copilotEmptyState.textContent = t("copilotEmptyState");
    } else if (
      currentText === I18N.en.copilotLoadingState ||
      currentText === I18N.uk.copilotLoadingState ||
      currentText === I18N.de.copilotLoadingState
    ) {
      copilotEmptyState.textContent = t("copilotLoadingState");
    } else if (
      currentText === I18N.en.copilotRequestFailed ||
      currentText === I18N.uk.copilotRequestFailed ||
      currentText === I18N.de.copilotRequestFailed
    ) {
      copilotEmptyState.textContent = t("copilotRequestFailed");
    }
  }

  const uiState = window.__runUiState || { isRunning: false, trigger: "primary" };
  syncRetryButton(uiState.isRunning, uiState.trigger);

  document.querySelectorAll(".lang-btn").forEach(btn => {
    btn.classList.toggle("active", btn.dataset.lang === getLang());
  });

  const progressWrap = document.getElementById("pipelineProgressWrap");
  if (progressWrap) {
    if (progressWrap.classList.contains("running")) {
      updatePipelineProgress(pipelineProgressValue, null, "running");
    } else if (progressWrap.classList.contains("success")) {
      updatePipelineProgress(100, "progressCompleted", "success");
    } else if (progressWrap.classList.contains("error")) {
      updatePipelineProgress(100, "progressFailed", "error");
    } else {
      resetPipelineProgress();
    }
  }

  refreshRunScopeHint();

  const progressNote = document.getElementById("pipelineProgressNote");
  if (progressNote && !progressNote.classList.contains("hidden")) {
    const state = progressNote.dataset.state || "running";

    if (state === "success") {
      progressNote.textContent = t("progressClientFinishedNote");
    } else if (state === "error") {
      progressNote.textContent = t("progressClientFailedNote");
    } else {
      progressNote.textContent = t("progressClientEstimateNote");
    }
  }
}

function initLangSwitcher() {
  document.querySelectorAll(".lang-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      setLang(btn.dataset.lang);
      applyTranslations();

      const resultWrap = document.getElementById("resultWrap");
      const hasVisibleResult =
        resultWrap && !resultWrap.classList.contains("hidden");

      if (hasVisibleResult && window.__lastResultData) {
        renderResult(window.__lastResultData);
      }

      if (hasVisibleResult && window.__lastCopilotResponse) {
        renderCopilotResult(window.__lastCopilotResponse);
      }
    });
  });
}

document.addEventListener("DOMContentLoaded", () => {
  applyTranslations();
  initLangSwitcher();

  const runPipelineBtn = document.getElementById("runPipelineBtn");
  if (runPipelineBtn) {
    runPipelineBtn.addEventListener("click", runPipeline);
  }

  const fillSampleBtn = document.getElementById("fillSampleBtn");
  if (fillSampleBtn) {
    fillSampleBtn.addEventListener("click", loadSample);
  }

  const clearBtn = document.getElementById("clearBtn");
  if (clearBtn) {
    clearBtn.addEventListener("click", clearForm);
  }

  const retryLastBtn = document.getElementById("retryLastBtn");
  if (retryLastBtn) {
    retryLastBtn.addEventListener("click", retryLastRun);
  }

  const copyJsonBtn = document.getElementById("copyJsonBtn");
  if (copyJsonBtn) {
    copyJsonBtn.addEventListener("click", () => {
      copyText(window.__lastJson, t("statusJsonCopied"));
    });
  }

    const runScopeSelect = document.getElementById("run_scope");
    if (runScopeSelect) {
      runScopeSelect.addEventListener("change", () => {
        refreshRunScopeHint();
        markPresetAsManual();
      });
    }

    const manualPresetFields = [
      "task_text",
      "targets",
      "desired_fields",
      "output_format"
    ];

    manualPresetFields.forEach((id) => {
      const el = document.getElementById(id);
      if (!el) return;

      const eventName = el.tagName === "SELECT" ? "change" : "input";
      el.addEventListener(eventName, () => {
        markPresetAsManual();
      });
    });

    const presetSelect = document.getElementById("preset_key");
    if (presetSelect) {
      presetSelect.addEventListener("change", () => {
        const key = String(presetSelect.value || "").trim();

        if (!key || key === "__manual__") {
          clearStatus();
          return;
        }

        applyPreset(key);
      });
    }

    const applyCopilotBtn = document.getElementById("applyCopilotBtn");
    if (applyCopilotBtn) {
      applyCopilotBtn.addEventListener("click", () => {
        applyCopilotSuggestedPayload(window.__lastCopilotSuggestedPayload);
      });
    }

    window.__lastJson = "";
    window.__lastPayload = null;
    window.__lastRunMeta = null;
    window.__lastResultData = null;
    window.__lastCopilotResponse = null;
    window.__lastCopilotSuggestedPayload = null;
    window.__runUiState = { isRunning: false, trigger: "primary" };

    resetCopilotPanel(true);
    syncRetryButton(false, "primary");
    refreshRunScopeHint();
    resetPipelineProgress();
  });