import pytest

from app.models.entities import Platform


@pytest.mark.asyncio
async def test_streamer_crud_and_adapter_config(tmp_recorder_paths, client, auth_headers):
    config, _ = tmp_recorder_paths
    create = await client.post(
        "/streamers",
        headers=auth_headers,
        json={
            "name": "测试主播",
            "platform": Platform.douyin.value,
            "url": "https://v.douyin.com/test/",
            "quality": "origin",
            "enabled": True,
        },
    )
    assert create.status_code == 201
    sid = create.json()["id"]
    text = config.read_text(encoding="utf-8")
    assert "测试主播" in text
    assert "https://v.douyin.com/test/" in text

    lst = await client.get("/streamers", headers=auth_headers)
    assert len(lst.json()) == 1

    stop = await client.post(f"/streamers/{sid}/stop", headers=auth_headers)
    assert stop.status_code == 200

    delete = await client.delete(f"/streamers/{sid}", headers=auth_headers)
    assert delete.status_code == 204
    text_after = config.read_text(encoding="utf-8")
    assert "测试主播" not in text_after
    gone = await client.get(f"/streamers/{sid}", headers=auth_headers)
    assert gone.status_code == 404


@pytest.mark.asyncio
async def test_adapter_format_matches_douyin_style(tmp_recorder_paths):
    from app.adapters.external import ExternalProcessAdapter
    from app.models.entities import Streamer, Platform

    config, _ = tmp_recorder_paths
    adapter = ExternalProcessAdapter(config_path=str(config))
    s = Streamer(
        id=1,
        name="DNF白手温柔",
        platform=Platform.douyin,
        url="https://v.douyin.com/jqjoEB1M_iA/",
        quality="origin",
        enabled=True,
    )
    await adapter.add(s)
    line = config.read_text(encoding="utf-8").strip()
    assert line.endswith(",主播: DNF白手温柔")
    assert line.startswith("原画,https://v.douyin.com/")
    assert "0@3.com" not in line


@pytest.mark.asyncio
async def test_adapter_kuaishou_line_format(tmp_recorder_paths):
    from app.adapters.external import ExternalProcessAdapter
    from app.models.entities import Streamer, Platform

    config, _ = tmp_recorder_paths
    adapter = ExternalProcessAdapter(config_path=str(config))
    s = Streamer(
        id=2,
        name="快手测试",
        platform=Platform.kuaishou,
        url="https://live.kuaishou.com/u/demo_user",
        quality="origin",
        enabled=True,
    )
    await adapter.add(s)
    line = config.read_text(encoding="utf-8").strip()
    assert line == "原画,https://live.kuaishou.com/u/demo_user,主播: 快手测试"


@pytest.mark.asyncio
async def test_delete_purges_config_line_with_fullwidth_colon(tmp_recorder_paths):
    from app.adapters.external import ExternalProcessAdapter

    config, _ = tmp_recorder_paths
    config.write_text(
        "原画,https://v.douyin.com/abc/,主播：全角名\n",
        encoding="utf-8",
    )
    adapter = ExternalProcessAdapter(config_path=str(config))
    await adapter.remove(1, "全角名", purge=True)
    assert config.read_text(encoding="utf-8").strip() == ""
