import dingtalk_stream_bot as bot


def test_build_wec_data_groups_by_season_and_category():
    races = [
        {'season': 2025, 'round': 2, 'name': 'B'},
        {'season': 2025, 'round': 1, 'name': 'A'},
        {'season': 2026, 'round': 1, 'name': 'C'},
    ]
    standings = [
        {'season': 2025, 'category': 'hypercar_teams', 'pos': 2, 'entity': 'T2'},
        {'season': 2025, 'category': 'hypercar_teams', 'pos': 1, 'entity': 'T1'},
        {'season': 2026, 'category': 'hypercar_drivers', 'pos': 1, 'entity': 'D1'},
    ]
    data = bot.build_wec_data(races, standings)
    assert list(data.keys()) == [2026, 2025]
    assert [r['name'] for r in data[2025]['calendar']] == ['B', 'A']
    assert data[2026]['calendar'] == [{'season': 2026, 'round': 1, 'name': 'C'}]
    assert [r['entity'] for r in data[2025]['standings']['hypercar_teams']] == ['T2', 'T1']
    assert list(data[2026]['standings'].keys()) == ['hypercar_drivers']


def test_build_wec_data_empty():
    assert bot.build_wec_data([], []) == {}


def test_trim_history_keeps_last_n_in_order():
    msgs = [{'role': 'user', 'content': str(i)} for i in range(15)]
    kept = bot.trim_history(msgs)
    assert len(kept) == bot.HISTORY_LEN
    assert [m['content'] for m in kept] == [str(i) for i in range(15 - bot.HISTORY_LEN, 15)]
    assert bot.trim_history([]) == []


def test_validate_secrets_accepts_complete_nested_config():
    secrets = {
        'dingtalk_client_id': 'x', 'dingtalk_client_secret': 'y', 'deepseek_api_key': 'z',
        'mysql': {'user': 'wec', 'password': 'p', 'database': 'wec_data'},
    }
    assert bot.validate_secrets(secrets) == []


def test_validate_secrets_reports_missing_and_flat_mysql():
    assert 'deepseek_api_key' in bot.validate_secrets({'dingtalk_client_id': 'x', 'dingtalk_client_secret': 'y'})
    flat = {
        'dingtalk_client_id': 'x', 'dingtalk_client_secret': 'y', 'deepseek_api_key': 'z',
        'user': 'wec', 'password': 'p', 'database': 'wec_data',
    }
    missing = bot.validate_secrets(flat)
    assert 'mysql.user' in missing and 'mysql.password' in missing and 'mysql.database' in missing


def test_validate_secrets_rejects_blank_values():
    secrets = {
        'dingtalk_client_id': '  ', 'dingtalk_client_secret': 'y', 'deepseek_api_key': 'z',
        'mysql': {'user': 'wec', 'password': '', 'database': 'wec_data'},
    }
    missing = bot.validate_secrets(secrets)
    assert 'dingtalk_client_id' in missing and 'mysql.password' in missing


def test_load_docs_reads_md_and_txt_with_headers(tmp_path):
    (tmp_path / 'b.md').write_text('rule B', encoding='utf-8')
    (tmp_path / 'a.txt').write_text('rule A', encoding='utf-8')
    (tmp_path / 'ignore.pdf').write_bytes(b'%PDF- fake')
    text = bot.load_docs(tmp_path)
    assert '## a.txt\nrule A' in text
    assert '## b.md\nrule B' in text
    assert 'ignore.pdf' not in text


def test_load_docs_skips_undecodable_and_empty_files(tmp_path):
    (tmp_path / 'bad.md').write_bytes(b'\xff\xfe\x00broken')
    (tmp_path / 'empty.md').write_text('   ', encoding='utf-8')
    (tmp_path / 'good.md').write_text('ok', encoding='utf-8')
    text = bot.load_docs(tmp_path)
    assert text == '## good.md\nok'


def test_load_docs_missing_dir_returns_empty(tmp_path):
    assert bot.load_docs(tmp_path / 'nope') == ''
    assert bot.load_docs(tmp_path) == ''