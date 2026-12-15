-- Schema-only catalog created by Lexifluent 0.7.15 (a015290).
-- Contains no user data. Keep this release fixture frozen.

CREATE TABLE channels (
    id INTEGER PRIMARY KEY,
    url TEXT NOT NULL UNIQUE,
    youtube_id TEXT,
    title TEXT NOT NULL,
    auto_download INTEGER NOT NULL DEFAULT 0,
    added_at INTEGER NOT NULL,
    checked_at INTEGER,
    baseline_at INTEGER,
    last_error TEXT,
    pinned_at INTEGER
);

CREATE TABLE videos (
    video_id TEXT PRIMARY KEY,
    subscription_id INTEGER REFERENCES channels(id) ON DELETE SET NULL,
    url TEXT NOT NULL,
    title TEXT NOT NULL,
    channel_title TEXT NOT NULL,
    channel_youtube_id TEXT,
    published_at INTEGER,
    duration REAL,
    view_count INTEGER,
    description TEXT NOT NULL DEFAULT '',
    thumbnail_url TEXT,
    live_status TEXT,
    live_retry_at INTEGER,
    auto_pending INTEGER NOT NULL DEFAULT 0,
    discovered_at INTEGER NOT NULL,
    metadata_checked_at INTEGER,
    metadata_attempted_at INTEGER,
    download_error TEXT,
    download_error_sig TEXT
);

CREATE TABLE media (
    video_id TEXT PRIMARY KEY REFERENCES videos(video_id) ON DELETE CASCADE,
    path TEXT NOT NULL UNIQUE,
    downloaded_at INTEGER NOT NULL,
    size_bytes INTEGER NOT NULL
);

CREATE TABLE playback (
    video_id TEXT PRIMARY KEY REFERENCES videos(video_id) ON DELETE CASCADE,
    position_seconds REAL NOT NULL DEFAULT 0,
    duration_seconds REAL,
    completed_at INTEGER,
    updated_at INTEGER NOT NULL
);

CREATE TABLE video_history (
    video_id TEXT PRIMARY KEY REFERENCES videos(video_id) ON DELETE CASCADE,
    downloaded_at INTEGER,
    removed_at INTEGER,
    files_removed INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE pipeline_jobs (
    video_id TEXT PRIMARY KEY REFERENCES videos(video_id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    state TEXT NOT NULL,
    stage TEXT NOT NULL,
    fraction REAL NOT NULL DEFAULT 0,
    label TEXT NOT NULL,
    started_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    owner_pid INTEGER, owner_started_at REAL, requested_ns INTEGER, force_live_check INTEGER NOT NULL DEFAULT 0, retry_at INTEGER, failures INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE vocab_sources (
    id INTEGER PRIMARY KEY,
    source_key TEXT NOT NULL UNIQUE,
    video_id TEXT,
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    path TEXT NOT NULL
);

CREATE TABLE vocab_words (
    id INTEGER PRIMARY KEY,
    language TEXT NOT NULL,
    normalized TEXT NOT NULL,
    UNIQUE(language, normalized)
);

CREATE TABLE vocab_lookups (
    id INTEGER PRIMARY KEY,
    cache_key TEXT NOT NULL UNIQUE,
    word_id INTEGER NOT NULL REFERENCES vocab_words(id),
    context_json TEXT NOT NULL,
    model TEXT NOT NULL,
    reasoning TEXT NOT NULL,
    prompt_version INTEGER NOT NULL,
    state TEXT NOT NULL DEFAULT 'pending' CHECK(state IN ('pending','working','ready','failed')),
    meaning TEXT,
    lemma TEXT,
    lemma_norm TEXT,
    lemma_meaning TEXT,
    part_of_speech TEXT,
    note TEXT,
    expression TEXT,
    ambiguous INTEGER CHECK(ambiguous IN (0,1)),
    error TEXT,
    lease_owner TEXT,
    lease_until REAL,
    updated_at REAL NOT NULL
);

CREATE TABLE vocab_clicks (
    id INTEGER PRIMARY KEY,
    event_id TEXT NOT NULL UNIQUE,
    source_id INTEGER NOT NULL REFERENCES vocab_sources(id),
    lookup_id INTEGER NOT NULL REFERENCES vocab_lookups(id),
    surface TEXT NOT NULL,
    clicked_at REAL NOT NULL,
    position_seconds REAL NOT NULL CHECK(position_seconds >= 0),
    cue_start_ms INTEGER NOT NULL CHECK(cue_start_ms >= 0),
    cue_end_ms INTEGER NOT NULL CHECK(cue_end_ms > cue_start_ms),
    token_start INTEGER NOT NULL CHECK(token_start >= 0),
    token_end INTEGER NOT NULL CHECK(token_end > token_start)
);

CREATE INDEX idx_vocab_clicks_lookup ON vocab_clicks(lookup_id);

CREATE INDEX idx_vocab_clicks_source ON vocab_clicks(source_id, cue_start_ms);

CREATE INDEX idx_vocab_clicks_date ON vocab_clicks(clicked_at DESC);

CREATE INDEX idx_vocab_pending ON vocab_lookups(state, lease_until, id);

CREATE INDEX idx_vocab_lookup_word ON vocab_lookups(word_id);

CREATE TABLE practice_questions (
    id INTEGER PRIMARY KEY,
    lookup_id INTEGER NOT NULL REFERENCES vocab_lookups(id),
    direction TEXT NOT NULL CHECK(direction IN ('nl_en','en_nl','sound_nl')),
    body_json TEXT NOT NULL,
    validation_json TEXT NOT NULL,
    model TEXT NOT NULL,
    reasoning TEXT NOT NULL,
    prompt_version INTEGER NOT NULL,
    created_at REAL NOT NULL,
    flagged_at REAL
);

CREATE INDEX idx_practice_questions ON practice_questions(lookup_id,direction,flagged_at);

CREATE TABLE practice_sessions (
    id TEXT PRIMARY KEY,
    direction TEXT NOT NULL CHECK(direction IN ('nl_en','en_nl','sound_nl')),
    requested_count INTEGER NOT NULL CHECK(requested_count BETWEEN 1 AND 50),
    include_early INTEGER NOT NULL CHECK(include_early IN (0,1)),
    created_at REAL NOT NULL,
    finished_at REAL,
    status TEXT NOT NULL CHECK(status IN ('active','completed','stopped')),
    scheduler_json TEXT NOT NULL,
    typed INTEGER NOT NULL DEFAULT 0 CHECK(typed=0 OR (typed=1 AND direction='en_nl'))
);

CREATE TABLE practice_presentations (
    id INTEGER PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES practice_sessions(id),
    question_id INTEGER NOT NULL REFERENCES practice_questions(id),
    ordinal INTEGER NOT NULL CHECK(ordinal >= 1),
    choices_json TEXT NOT NULL,
    correct_idx INTEGER NOT NULL CHECK(correct_idx BETWEEN 0 AND 2),
    shown_at REAL,
    answered_at REAL,
    selected_idx INTEGER CHECK(selected_idx BETWEEN 0 AND 2),
    answer_text TEXT CHECK(answer_text IS NULL OR LENGTH(TRIM(answer_text)) BETWEEN 1 AND 2000),
    draft_text TEXT NOT NULL DEFAULT '' CHECK(LENGTH(draft_text)<=2000),
    elapsed_ms INTEGER CHECK(elapsed_ms >= 0),
    unsure INTEGER CHECK(unsure IN (0,1)),
    outcome TEXT CHECK(outcome IN ('correct','wrong','skipped','invalid')),
    rating INTEGER CHECK(rating BETWEEN 1 AND 4),
    recall REAL CHECK(recall BETWEEN 0 AND 1),
    due_at REAL,
    before_json TEXT,
    after_json TEXT,
    log_json TEXT,
    UNIQUE(session_id,ordinal)
);

CREATE INDEX idx_practice_presentations_question ON practice_presentations(question_id);

CREATE INDEX idx_practice_presentations_date ON practice_presentations(shown_at);

CREATE TABLE practice_states (
    word_id INTEGER NOT NULL REFERENCES vocab_words(id),
    direction TEXT NOT NULL CHECK(direction IN ('nl_en','en_nl','sound_nl')),
    card_json TEXT NOT NULL,
    due_at REAL NOT NULL,
    PRIMARY KEY(word_id,direction)
);

CREATE TABLE verb_lemmas (
    id INTEGER PRIMARY KEY,
    lemma TEXT NOT NULL UNIQUE,
    family TEXT NOT NULL,
    transitive INTEGER NOT NULL CHECK(transitive IN (0,1))
);

CREATE TABLE verb_vocab_links (
    lookup_id INTEGER PRIMARY KEY REFERENCES vocab_lookups(id),
    verb_id INTEGER REFERENCES verb_lemmas(id),
    source_stamp REAL NOT NULL,
    model TEXT NOT NULL,
    reasoning TEXT NOT NULL,
    prompt_version INTEGER NOT NULL,
    evidence_json TEXT NOT NULL,
    checked_at REAL NOT NULL
);

CREATE INDEX idx_verb_vocab_links ON verb_vocab_links(verb_id);

CREATE TABLE verb_targets (
    id INTEGER PRIMARY KEY,
    verb_id INTEGER NOT NULL REFERENCES verb_lemmas(id),
    tense TEXT NOT NULL,
    subject TEXT NOT NULL,
    structure TEXT NOT NULL,
    UNIQUE(verb_id,tense,subject,structure)
);

CREATE TABLE verb_questions (
    id INTEGER PRIMARY KEY,
    target_id INTEGER NOT NULL REFERENCES verb_targets(id),
    body_json TEXT NOT NULL,
    validation_json TEXT NOT NULL,
    model TEXT NOT NULL,
    reasoning TEXT NOT NULL,
    prompt_version INTEGER NOT NULL,
    created_at REAL NOT NULL,
    flagged_at REAL
);

CREATE INDEX idx_verb_questions ON verb_questions(target_id,model,reasoning,prompt_version,flagged_at);

CREATE TABLE verb_source_translations (
    question_id INTEGER NOT NULL REFERENCES verb_questions(id),
    model TEXT NOT NULL,
    reasoning TEXT NOT NULL,
    prompt_version INTEGER NOT NULL,
    english TEXT NOT NULL CHECK(LENGTH(TRIM(english))>0),
    created_at REAL NOT NULL,
    PRIMARY KEY(question_id,model,reasoning,prompt_version)
);

CREATE TABLE verb_sessions (
    id TEXT PRIMARY KEY,
    options_json TEXT NOT NULL,
    scheduler_json TEXT NOT NULL,
    created_at REAL NOT NULL,
    finished_at REAL,
    status TEXT NOT NULL CHECK(status IN ('active','completed','stopped')),
    variant TEXT NOT NULL DEFAULT '' CHECK(variant IN ('','forms'))
);

CREATE TABLE verb_presentations (
    id INTEGER PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES verb_sessions(id),
    question_id INTEGER NOT NULL REFERENCES verb_questions(id),
    ordinal INTEGER NOT NULL CHECK(ordinal >= 1),
    shown_at REAL,
    answered_at REAL,
    answer_text TEXT CHECK(answer_text IS NULL OR LENGTH(TRIM(answer_text)) BETWEEN 1 AND 2000),
    elapsed_ms INTEGER CHECK(elapsed_ms >= 0),
    outcome TEXT CHECK(outcome IN ('correct','wrong','invalid')),
    grade_json TEXT,
    grader_model TEXT,
    grader_reasoning TEXT,
    grade_version INTEGER,
    graded_at REAL,
    rating INTEGER CHECK(rating BETWEEN 1 AND 4),
    recall REAL CHECK(recall BETWEEN 0 AND 1),
    due_at REAL,
    before_json TEXT,
    after_json TEXT,
    log_json TEXT,
    UNIQUE(session_id,ordinal),
    CHECK((answer_text IS NULL) = (answered_at IS NULL)),
    CHECK(answer_text IS NULL OR (shown_at IS NOT NULL AND elapsed_ms IS NOT NULL)),
    CHECK(outcome NOT IN ('correct','wrong') OR (answer_text IS NOT NULL AND grade_json IS NOT NULL AND graded_at IS NOT NULL))
);

CREATE INDEX idx_verb_presentations_question ON verb_presentations(question_id);

CREATE INDEX idx_verb_answers ON verb_presentations(answered_at)
    WHERE answered_at IS NOT NULL AND answer_text IS NOT NULL;

CREATE TABLE verb_assessments (
    presentation_id INTEGER NOT NULL REFERENCES verb_presentations(id),
    axis TEXT NOT NULL CHECK(axis IN ('tense','subject','structure','verb')),
    correct INTEGER NOT NULL CHECK(correct IN (0,1)),
    PRIMARY KEY(presentation_id,axis)
);

CREATE TABLE verb_errors (
    id INTEGER PRIMARY KEY,
    presentation_id INTEGER NOT NULL REFERENCES verb_presentations(id),
    ordinal INTEGER NOT NULL,
    kind TEXT NOT NULL,
    axis TEXT NOT NULL,
    evidence TEXT NOT NULL,
    correction TEXT NOT NULL,
    explanation TEXT NOT NULL,
    FOREIGN KEY(presentation_id,axis) REFERENCES verb_assessments(presentation_id,axis),
    UNIQUE(presentation_id,ordinal)
);

CREATE INDEX idx_verb_error_kind ON verb_errors(kind,presentation_id);

CREATE TABLE verb_states (
    target_id INTEGER PRIMARY KEY REFERENCES verb_targets(id),
    card_json TEXT NOT NULL,
    due_at REAL NOT NULL
);

CREATE TABLE sentence_questions (
    id INTEGER PRIMARY KEY,
    direction TEXT NOT NULL CHECK(direction IN ('nl_en','en_nl','listen_nl')),
    anchor_word_id INTEGER NOT NULL REFERENCES vocab_words(id),
    focus_key TEXT NOT NULL,
    scene TEXT NOT NULL,
    body_json TEXT NOT NULL,
    validation_json TEXT NOT NULL,
    model TEXT NOT NULL,
    reasoning TEXT NOT NULL,
    prompt_version INTEGER NOT NULL,
    created_at REAL NOT NULL,
    flagged_at REAL
);

CREATE INDEX idx_sentence_cache ON sentence_questions(direction,focus_key,model,reasoning,prompt_version,flagged_at);

CREATE TABLE sentence_question_words (
    question_id INTEGER NOT NULL REFERENCES sentence_questions(id),
    lookup_id INTEGER NOT NULL REFERENCES vocab_lookups(id),
    ordinal INTEGER NOT NULL,
    PRIMARY KEY(question_id,lookup_id),
    UNIQUE(question_id,ordinal)
);

CREATE TABLE sentence_sessions (
    id TEXT PRIMARY KEY,
    direction TEXT NOT NULL CHECK(direction IN ('nl_en','en_nl','listen_nl')),
    options_json TEXT NOT NULL,
    scheduler_json TEXT NOT NULL,
    created_at REAL NOT NULL,
    finished_at REAL,
    status TEXT NOT NULL CHECK(status IN ('active','completed','stopped'))
);

CREATE TABLE sentence_presentations (
    id INTEGER PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sentence_sessions(id),
    question_id INTEGER NOT NULL REFERENCES sentence_questions(id),
    ordinal INTEGER NOT NULL CHECK(ordinal>=1),
    shown_at REAL,
    answered_at REAL,
    answer_text TEXT CHECK(answer_text IS NULL OR LENGTH(TRIM(answer_text)) BETWEEN 1 AND 2000),
    elapsed_ms INTEGER CHECK(elapsed_ms>=0),
    outcome TEXT CHECK(outcome IN ('correct','wrong','invalid')),
    grade_json TEXT,
    grader_model TEXT,
    grader_reasoning TEXT,
    grade_version INTEGER,
    graded_at REAL,
    rating INTEGER CHECK(rating BETWEEN 1 AND 4),
    recall REAL CHECK(recall BETWEEN 0 AND 1),
    due_at REAL,
    before_json TEXT,
    after_json TEXT,
    log_json TEXT,
    UNIQUE(session_id,ordinal),
    CHECK((answer_text IS NULL)=(answered_at IS NULL)),
    CHECK(answer_text IS NULL OR (shown_at IS NOT NULL AND elapsed_ms IS NOT NULL)),
    CHECK(outcome NOT IN ('correct','wrong') OR (answer_text IS NOT NULL AND grade_json IS NOT NULL AND graded_at IS NOT NULL))
);

CREATE INDEX idx_sentence_answers ON sentence_presentations(answered_at)
    WHERE answered_at IS NOT NULL AND answer_text IS NOT NULL;

CREATE INDEX idx_sentence_presentations_question ON sentence_presentations(question_id);

CREATE TABLE sentence_assessments (
    presentation_id INTEGER NOT NULL REFERENCES sentence_presentations(id),
    lookup_id INTEGER NOT NULL REFERENCES vocab_lookups(id),
    meaning_correct INTEGER NOT NULL CHECK(meaning_correct IN (0,1)),
    target_used INTEGER NOT NULL CHECK(target_used IN (0,1)),
    form_correct INTEGER CHECK(form_correct IN (0,1)),
    explanation TEXT NOT NULL,
    scheduled INTEGER NOT NULL CHECK(scheduled IN (0,1)),
    rating INTEGER CHECK(rating BETWEEN 1 AND 4),
    recall REAL CHECK(recall BETWEEN 0 AND 1),
    due_at REAL,
    before_json TEXT,
    after_json TEXT,
    log_json TEXT,
    PRIMARY KEY(presentation_id,lookup_id)
);

CREATE TABLE sentence_forms (
    presentation_id INTEGER NOT NULL,
    lookup_id INTEGER NOT NULL,
    feature TEXT NOT NULL,
    correct INTEGER CHECK(correct IN (0,1)),
    explanation TEXT NOT NULL,
    PRIMARY KEY(presentation_id,lookup_id,feature),
    FOREIGN KEY(presentation_id,lookup_id) REFERENCES sentence_assessments(presentation_id,lookup_id)
);

CREATE INDEX idx_sentence_assessment_word ON sentence_assessments(lookup_id,presentation_id);

CREATE TABLE sentence_errors (
    id INTEGER PRIMARY KEY,
    presentation_id INTEGER NOT NULL REFERENCES sentence_presentations(id),
    ordinal INTEGER NOT NULL,
    kind TEXT NOT NULL,
    evidence TEXT NOT NULL,
    correction TEXT NOT NULL,
    explanation TEXT NOT NULL,
    UNIQUE(presentation_id,ordinal)
);

CREATE TABLE sentence_error_words (
    error_id INTEGER NOT NULL REFERENCES sentence_errors(id),
    lookup_id INTEGER NOT NULL REFERENCES vocab_lookups(id),
    PRIMARY KEY(error_id,lookup_id)
);

CREATE TABLE sentence_states (
    word_id INTEGER NOT NULL REFERENCES vocab_words(id),
    direction TEXT NOT NULL CHECK(direction IN ('nl_en','en_nl','listen_nl')),
    card_json TEXT NOT NULL,
    due_at REAL NOT NULL,
    PRIMARY KEY(word_id,direction)
);

CREATE TABLE sentence_question_states (
    question_id INTEGER PRIMARY KEY REFERENCES sentence_questions(id),
    card_json TEXT NOT NULL,
    due_at REAL NOT NULL
);

CREATE INDEX idx_sentence_due ON sentence_question_states(due_at);

CREATE TABLE sentence_checks (
    presentation_id INTEGER PRIMARY KEY REFERENCES sentence_presentations(id),
    state TEXT NOT NULL CHECK(state IN ('queued','checking','failed','done')),
    owner TEXT,
    lease_until REAL NOT NULL DEFAULT 0,
    attempts INTEGER NOT NULL DEFAULT 0,
    error TEXT NOT NULL DEFAULT ''
);

CREATE TABLE sentence_drafts (
    presentation_id INTEGER PRIMARY KEY REFERENCES sentence_presentations(id),
    text TEXT NOT NULL,
    elapsed_ms INTEGER NOT NULL CHECK(elapsed_ms>=0)
);

CREATE TABLE sentence_feedback_views (
    presentation_id INTEGER PRIMARY KEY REFERENCES sentence_presentations(id),
    viewed_at REAL NOT NULL
);

CREATE TABLE verb_checks (
    presentation_id INTEGER PRIMARY KEY REFERENCES verb_presentations(id),
    state TEXT NOT NULL CHECK(state IN ('queued','checking','failed','done')),
    owner TEXT,
    lease_until REAL NOT NULL DEFAULT 0,
    attempts INTEGER NOT NULL DEFAULT 0,
    error TEXT NOT NULL DEFAULT ''
);

CREATE TABLE verb_drafts (
    presentation_id INTEGER PRIMARY KEY REFERENCES verb_presentations(id),
    text TEXT NOT NULL,
    elapsed_ms INTEGER NOT NULL CHECK(elapsed_ms>=0)
);

CREATE TABLE verb_feedback_views (
    presentation_id INTEGER PRIMARY KEY REFERENCES verb_presentations(id),
    viewed_at REAL NOT NULL
);

CREATE TABLE listening_assets (
    cache_key TEXT PRIMARY KEY,
    voice_profile TEXT NOT NULL,
    normal_sha256 TEXT NOT NULL,
    slow_sha256 TEXT NOT NULL,
    normal_seconds REAL NOT NULL CHECK(normal_seconds>0),
    slow_seconds REAL NOT NULL CHECK(slow_seconds>0),
    created_at REAL NOT NULL,
    settings_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE listening_audio (
    question_id INTEGER NOT NULL REFERENCES sentence_questions(id),
    cache_key TEXT NOT NULL REFERENCES listening_assets(cache_key),
    PRIMARY KEY(question_id,cache_key)
);

CREATE TABLE listening_plays (
    id INTEGER PRIMARY KEY,
    presentation_id INTEGER NOT NULL REFERENCES sentence_presentations(id),
    played_at REAL NOT NULL,
    speed TEXT NOT NULL CHECK(speed IN ('normal','slow')),
    before_answer INTEGER NOT NULL CHECK(before_answer IN (0,1)),
    cache_key TEXT NOT NULL REFERENCES listening_assets(cache_key)
);

CREATE INDEX idx_listening_plays ON listening_plays(presentation_id,played_at);

CREATE TABLE listening_glosses (
    question_id INTEGER NOT NULL REFERENCES sentence_questions(id),
    dutch TEXT NOT NULL,
    english TEXT NOT NULL,
    PRIMARY KEY(question_id,dutch)
);

CREATE TABLE practice_preparation (
    track TEXT PRIMARY KEY,
    owner TEXT,
    lease_until REAL NOT NULL DEFAULT 0,
    next_at REAL NOT NULL DEFAULT 0,
    error TEXT NOT NULL DEFAULT '',
    failures INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE practice_stock (
    direction TEXT PRIMARY KEY,
    options_json TEXT NOT NULL,
    created_at REAL NOT NULL
);

CREATE TABLE practice_stock_questions (
    direction TEXT NOT NULL REFERENCES practice_stock(direction) ON DELETE CASCADE,
    ordinal INTEGER NOT NULL CHECK(ordinal>=1),
    question_id INTEGER NOT NULL REFERENCES practice_questions(id),
    display_json TEXT NOT NULL,
    PRIMARY KEY(direction,ordinal),
    UNIQUE(direction,question_id)
);

CREATE TABLE verb_stock (
    direction TEXT PRIMARY KEY,
    options_json TEXT NOT NULL,
    created_at REAL NOT NULL
);

CREATE TABLE verb_stock_questions (
    direction TEXT NOT NULL REFERENCES verb_stock(direction) ON DELETE CASCADE,
    ordinal INTEGER NOT NULL CHECK(ordinal>=1),
    question_id INTEGER NOT NULL REFERENCES verb_questions(id),
    display_json TEXT NOT NULL,
    PRIMARY KEY(direction,ordinal),
    UNIQUE(direction,question_id)
);

CREATE TABLE sentence_stock (
    direction TEXT PRIMARY KEY,
    options_json TEXT NOT NULL,
    created_at REAL NOT NULL
);

CREATE TABLE sentence_stock_questions (
    direction TEXT NOT NULL REFERENCES sentence_stock(direction) ON DELETE CASCADE,
    ordinal INTEGER NOT NULL CHECK(ordinal>=1),
    question_id INTEGER NOT NULL REFERENCES sentence_questions(id),
    display_json TEXT NOT NULL,
    PRIMARY KEY(direction,ordinal),
    UNIQUE(direction,question_id)
);

CREATE TABLE word_order_stock (
    direction TEXT PRIMARY KEY,
    options_json TEXT NOT NULL,
    created_at REAL NOT NULL
);

CREATE TABLE word_order_stock_questions (
    direction TEXT NOT NULL REFERENCES word_order_stock(direction) ON DELETE CASCADE,
    ordinal INTEGER NOT NULL CHECK(ordinal>=1),
    question_id INTEGER NOT NULL REFERENCES word_order_questions(id),
    display_json TEXT NOT NULL,
    PRIMARY KEY(direction,ordinal),
    UNIQUE(direction,question_id)
);

CREATE TABLE vocab_enrichments (
    id INTEGER PRIMARY KEY,
    sentence_id INTEGER UNIQUE REFERENCES sentence_presentations(id),
    verb_id INTEGER UNIQUE REFERENCES verb_presentations(id),
    model TEXT NOT NULL,reasoning TEXT NOT NULL,version INTEGER NOT NULL,
    response_json TEXT NOT NULL,created_at REAL NOT NULL,
    CHECK((sentence_id IS NOT NULL)+(verb_id IS NOT NULL)=1)
);

CREATE TABLE vocab_errors (
    id INTEGER PRIMARY KEY,
    enrichment_id INTEGER NOT NULL REFERENCES vocab_enrichments(id),
    ordinal INTEGER NOT NULL,typed TEXT NOT NULL,dutch TEXT NOT NULL,english TEXT NOT NULL,note TEXT NOT NULL,
    UNIQUE(enrichment_id,ordinal)
);

CREATE TABLE vocab_error_words (
    error_id INTEGER NOT NULL REFERENCES vocab_errors(id),
    role TEXT NOT NULL CHECK(role IN ('intended','confused')),
    lookup_id INTEGER NOT NULL REFERENCES vocab_lookups(id),
    PRIMARY KEY(error_id,role)
);

CREATE INDEX idx_vocab_error_lookup ON vocab_error_words(lookup_id);

CREATE TABLE word_transfers (
    id INTEGER PRIMARY KEY,
    word_id INTEGER NOT NULL REFERENCES vocab_words(id),
    lookup_id INTEGER NOT NULL REFERENCES vocab_lookups(id),
    direction TEXT NOT NULL CHECK(direction IN ('nl_en','en_nl')),
    sentence_id INTEGER REFERENCES sentence_presentations(id),
    verb_id INTEGER REFERENCES verb_presentations(id),
    correct INTEGER NOT NULL CHECK(correct IN (0,1)),
    answered_at REAL NOT NULL,
    elapsed_ms INTEGER NOT NULL,
    scheduler_json TEXT NOT NULL,
    include_early INTEGER NOT NULL CHECK(include_early IN (0,1)),
    scheduled INTEGER NOT NULL CHECK(scheduled IN (0,1)),
    rating INTEGER,recall REAL,due_at REAL,before_json TEXT,after_json TEXT,log_json TEXT,
    CHECK((sentence_id IS NOT NULL)+(verb_id IS NOT NULL)=1),
    UNIQUE(sentence_id,word_id,direction),UNIQUE(verb_id,word_id,direction)
);

CREATE INDEX idx_word_transfers_skill ON word_transfers(word_id,direction,answered_at);

CREATE TABLE vocab_audits (
    id INTEGER PRIMARY KEY, cache_key TEXT NOT NULL UNIQUE, document_json TEXT NOT NULL,
    model TEXT NOT NULL, reasoning TEXT NOT NULL, version INTEGER NOT NULL,
    state TEXT NOT NULL DEFAULT 'pending' CHECK(state IN ('pending','working','verify','verifying','done','failed')),
    proposal_json TEXT, result_json TEXT, repair_json TEXT, error TEXT NOT NULL DEFAULT '',
    owner TEXT, lease_until REAL NOT NULL DEFAULT 0
);

CREATE TABLE vocab_audit_sources (
    id INTEGER PRIMARY KEY, audit_id INTEGER NOT NULL REFERENCES vocab_audits(id),
    lookup_id INTEGER REFERENCES vocab_lookups(id),
    practice_id INTEGER REFERENCES practice_presentations(id),
    sentence_id INTEGER REFERENCES sentence_presentations(id),
    applied INTEGER NOT NULL DEFAULT 0 CHECK(applied IN (0,1)),
    CHECK((lookup_id IS NOT NULL)+(practice_id IS NOT NULL)+(sentence_id IS NOT NULL)=1),
    UNIQUE(audit_id,lookup_id), UNIQUE(audit_id,practice_id), UNIQUE(audit_id,sentence_id)
);

CREATE TABLE vocab_additions (
    id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL REFERENCES vocab_audit_sources(id),
    lookup_id INTEGER NOT NULL REFERENCES vocab_lookups(id),
    role TEXT NOT NULL CHECK(role IN ('intended','confused','component')),
    parent TEXT NOT NULL DEFAULT '', review INTEGER NOT NULL CHECK(review IN (0,1)),
    CHECK(role<>'component' OR review=0), UNIQUE(source_id,lookup_id,role,parent)
);

CREATE INDEX idx_vocab_audit_work ON vocab_audits(state,lease_until,id);

CREATE INDEX idx_vocab_addition_lookup ON vocab_additions(lookup_id);

CREATE TABLE vocab_exclusions (
    language TEXT NOT NULL, lemma_norm TEXT NOT NULL, reason TEXT NOT NULL,
    evidence_json TEXT NOT NULL, archived_json TEXT NOT NULL, removed_at REAL NOT NULL,
    PRIMARY KEY(language,lemma_norm)
);

CREATE TABLE vocab_retained_components (
    lookup_id INTEGER PRIMARY KEY REFERENCES vocab_lookups(id),
    parent TEXT NOT NULL, reason TEXT NOT NULL, retained_at REAL NOT NULL
);

CREATE TABLE vocab_repairs (
    language TEXT NOT NULL, old_lemma TEXT NOT NULL, new_lemma TEXT NOT NULL,
    reason TEXT NOT NULL, before_json TEXT NOT NULL, repaired_at REAL NOT NULL,
    PRIMARY KEY(language,old_lemma)
);

CREATE TABLE comprehension_passages (
    id INTEGER PRIMARY KEY, content_key TEXT NOT NULL, body_json TEXT NOT NULL,
    targets_json TEXT NOT NULL, model TEXT NOT NULL, reasoning TEXT NOT NULL, version INTEGER NOT NULL,
    validation_json TEXT, error TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL,
    flagged_at REAL, flag_reason TEXT NOT NULL DEFAULT ''
);

CREATE INDEX idx_comprehension_pool ON comprehension_passages(content_key,model,version,id);

CREATE TABLE comprehension_questions (
    id INTEGER PRIMARY KEY, passage_id INTEGER NOT NULL REFERENCES comprehension_passages(id),
    ordinal INTEGER NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('mc','open')), body_json TEXT NOT NULL,
    UNIQUE(passage_id,ordinal)
);

CREATE TABLE comprehension_targets (
    passage_id INTEGER NOT NULL REFERENCES comprehension_passages(id),
    word_id INTEGER NOT NULL REFERENCES vocab_words(id), lookup_id INTEGER NOT NULL REFERENCES vocab_lookups(id),
    PRIMARY KEY(passage_id,word_id)
);

CREATE TABLE comprehension_sessions (
    id TEXT PRIMARY KEY, passage_id INTEGER NOT NULL REFERENCES comprehension_passages(id),
    direction TEXT NOT NULL CHECK(direction IN ('read','listen')), options_json TEXT NOT NULL,
    scheduler_json TEXT NOT NULL, created_at REAL NOT NULL, shown_at REAL, finished_at REAL,
    status TEXT NOT NULL CHECK(status IN ('ready','active','completed','stopped'))
);

CREATE UNIQUE INDEX idx_comprehension_active ON comprehension_sessions(direction) WHERE status='active';

CREATE INDEX idx_comprehension_ready ON comprehension_sessions(direction,status);

CREATE TABLE comprehension_presentations (
    id INTEGER PRIMARY KEY, session_id TEXT NOT NULL REFERENCES comprehension_sessions(id),
    question_id INTEGER NOT NULL REFERENCES comprehension_questions(id), ordinal INTEGER NOT NULL,
    shown_at REAL, answer_text TEXT, selected_idx INTEGER CHECK(selected_idx BETWEEN 0 AND 3),
    answered_at REAL, elapsed_ms INTEGER NOT NULL DEFAULT 0,
    outcome TEXT CHECK(outcome IN ('correct','wrong','invalid')), grade_json TEXT,
    score REAL CHECK(score BETWEEN 0 AND 1), language_correct INTEGER CHECK(language_correct IN (0,1)),
    graded_at REAL, viewed_at REAL, model TEXT, reasoning TEXT, version INTEGER,
    UNIQUE(session_id,ordinal), UNIQUE(session_id,question_id)
);

CREATE INDEX idx_comprehension_answers ON comprehension_presentations(answered_at);

CREATE TABLE comprehension_drafts (
    presentation_id INTEGER PRIMARY KEY REFERENCES comprehension_presentations(id),
    text TEXT NOT NULL, elapsed_ms INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE comprehension_checks (
    presentation_id INTEGER PRIMARY KEY REFERENCES comprehension_presentations(id),
    state TEXT NOT NULL CHECK(state IN ('queued','checking','done','failed')),
    owner TEXT, lease_until REAL NOT NULL DEFAULT 0, attempts INTEGER NOT NULL DEFAULT 0,
    error TEXT NOT NULL DEFAULT '', proposal_json TEXT
);

CREATE TABLE comprehension_assessments (
    id INTEGER PRIMARY KEY, presentation_id INTEGER NOT NULL REFERENCES comprehension_presentations(id),
    word_id INTEGER NOT NULL REFERENCES vocab_words(id), lookup_id INTEGER NOT NULL REFERENCES vocab_lookups(id),
    direction TEXT NOT NULL CHECK(direction IN ('nl_en','en_nl')),
    role TEXT NOT NULL CHECK(role IN ('target','intended','confused')),
    correct INTEGER NOT NULL CHECK(correct IN (0,1)),
    UNIQUE(presentation_id,word_id,direction)
);

CREATE INDEX idx_comprehension_word ON comprehension_assessments(word_id,direction);

CREATE TABLE comprehension_errors (
    id INTEGER PRIMARY KEY, presentation_id INTEGER NOT NULL REFERENCES comprehension_presentations(id),
    ordinal INTEGER NOT NULL, body_json TEXT NOT NULL, UNIQUE(presentation_id,ordinal)
);

CREATE TABLE comprehension_error_words (
    error_id INTEGER NOT NULL REFERENCES comprehension_errors(id),
    role TEXT NOT NULL CHECK(role IN ('intended','confused')),
    lookup_id INTEGER NOT NULL REFERENCES vocab_lookups(id), PRIMARY KEY(error_id,role)
);

CREATE TABLE comprehension_audio (
    passage_id INTEGER NOT NULL REFERENCES comprehension_passages(id), segment INTEGER NOT NULL,
    cache_key TEXT NOT NULL REFERENCES listening_assets(cache_key), PRIMARY KEY(passage_id,segment,cache_key)
);

CREATE TABLE comprehension_plays (
    id INTEGER PRIMARY KEY, session_id TEXT NOT NULL REFERENCES comprehension_sessions(id),
    cache_key TEXT NOT NULL REFERENCES listening_assets(cache_key), segment INTEGER NOT NULL,
    speed TEXT NOT NULL CHECK(speed IN ('normal','slow')), played_at REAL NOT NULL
);

CREATE TABLE word_order_questions (
    id INTEGER PRIMARY KEY,
    lookup_id INTEGER NOT NULL REFERENCES vocab_lookups(id),
    extras INTEGER NOT NULL CHECK(extras BETWEEN 0 AND 4),
    pattern TEXT NOT NULL,
    body_json TEXT NOT NULL,
    validation_json TEXT NOT NULL,
    model TEXT NOT NULL,
    reasoning TEXT NOT NULL,
    prompt_version INTEGER NOT NULL,
    created_at REAL NOT NULL,
    flagged_at REAL,
    variant TEXT NOT NULL DEFAULT 'words' CHECK(variant IN ('words','phrases'))
);

CREATE INDEX idx_word_order_lookup ON word_order_questions(lookup_id,extras,flagged_at);

CREATE TABLE word_order_sessions (
    id TEXT PRIMARY KEY,
    options_json TEXT NOT NULL,
    created_at REAL NOT NULL,
    finished_at REAL,
    status TEXT NOT NULL CHECK(status IN ('active','completed','stopped')),
    variant TEXT NOT NULL DEFAULT 'words' CHECK(variant IN ('words','phrases'))
);

CREATE TABLE word_order_presentations (
    id INTEGER PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES word_order_sessions(id),
    question_id INTEGER NOT NULL REFERENCES word_order_questions(id),
    ordinal INTEGER NOT NULL,
    tray_json TEXT NOT NULL,
    draft_json TEXT NOT NULL DEFAULT '[]',
    shown_at REAL,
    answered_at REAL,
    elapsed_ms INTEGER,
    answer_json TEXT,
    outcome TEXT CHECK(outcome IN ('correct','wrong','invalid')),
    grade_json TEXT,
    viewed_at REAL,
    UNIQUE(session_id,ordinal),
    UNIQUE(session_id,question_id)
);

CREATE INDEX idx_word_order_answered ON word_order_presentations(answered_at);

CREATE INDEX idx_word_order_presented ON word_order_presentations(question_id);

CREATE TABLE grammar_questions (
    id INTEGER PRIMARY KEY,
    topic TEXT NOT NULL,
    pattern TEXT NOT NULL,
    prompt TEXT NOT NULL,
    answer TEXT NOT NULL,
    explanation TEXT NOT NULL,
    flagged_at REAL,
    UNIQUE(prompt,answer)
);

CREATE TABLE grammar_sessions (
    id TEXT PRIMARY KEY,
    topic TEXT NOT NULL,
    scheduler_json TEXT NOT NULL,
    created_at REAL NOT NULL,
    finished_at REAL,
    status TEXT NOT NULL CHECK(status IN ('active','completed','stopped'))
);

CREATE UNIQUE INDEX idx_grammar_active ON grammar_sessions(topic) WHERE status='active';

CREATE TABLE grammar_presentations (
    id INTEGER PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES grammar_sessions(id),
    question_id INTEGER NOT NULL REFERENCES grammar_questions(id),
    ordinal INTEGER NOT NULL,
    shown_at REAL,
    draft_text TEXT NOT NULL DEFAULT '',
    answer_text TEXT,
    answered_at REAL,
    outcome TEXT CHECK(outcome IN ('correct','wrong','invalid')),
    due_at REAL,
    UNIQUE(session_id,ordinal),
    UNIQUE(session_id,question_id),
    CHECK((answer_text IS NULL)=(answered_at IS NULL))
);

CREATE INDEX idx_grammar_answers ON grammar_presentations(answered_at) WHERE answered_at IS NOT NULL;

CREATE INDEX idx_grammar_question_uses ON grammar_presentations(question_id);

CREATE TABLE grammar_states (
    question_id INTEGER PRIMARY KEY REFERENCES grammar_questions(id),
    card_json TEXT NOT NULL,
    due_at REAL NOT NULL
);

CREATE TABLE grammar_retries (
    prompt TEXT PRIMARY KEY,
    last_at REAL NOT NULL
);

CREATE TABLE settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE INDEX idx_videos_subscription ON videos(subscription_id);

CREATE INDEX idx_videos_published ON videos(published_at DESC);

CREATE INDEX idx_practice_submissions ON practice_presentations(answered_at) WHERE answered_at IS NOT NULL AND COALESCE(answer_text,selected_idx) IS NOT NULL;

CREATE UNIQUE INDEX idx_verb_active ON verb_sessions(variant) WHERE status='active';

CREATE UNIQUE INDEX idx_word_order_active ON word_order_sessions(variant) WHERE status='active';

CREATE UNIQUE INDEX idx_practice_active ON practice_sessions(direction) WHERE status='active';

CREATE UNIQUE INDEX idx_sentence_active ON sentence_sessions(direction) WHERE status='active';

CREATE INDEX idx_videos_metadata_queue
            ON videos(metadata_checked_at, metadata_attempted_at, discovered_at DESC)
            ;

PRAGMA user_version = 1;
