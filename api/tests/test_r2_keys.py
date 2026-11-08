from app.services.r2 import object_key_for_file, streamer_folder_from_path


def test_object_key_one_folder_per_streamer():
    assert object_key_for_file("直播_2026.mp4", streamer_name="张三") == "recordings/张三/直播_2026.mp4"
    assert object_key_for_file("a.mp4", streamer_name="张三") == "recordings/张三/a.mp4"
    assert object_key_for_file("b.mp4", streamer_name="李四") == "recordings/李四/b.mp4"


def test_object_key_from_db_path():
    key = object_key_for_file(
        "主播_日期_001.mp4",
        db_path="抖音直播/某某主播/主播_日期_001.mp4",
    )
    assert key == "recordings/某某主播/主播_日期_001.mp4"


def test_streamer_folder_from_path():
    assert streamer_folder_from_path("抖音直播/测试主播/x.mp4") == "测试主播"
    assert streamer_folder_from_path("x.mp4") is None


def test_sanitize_unsafe_chars():
    assert object_key_for_file("x.mp4", streamer_name="a/b|c") == "recordings/a_b_c/x.mp4"
