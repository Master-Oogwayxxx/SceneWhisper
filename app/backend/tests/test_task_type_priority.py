import asyncio
import json
import pytest
from unittest.mock import MagicMock, patch
from sqlalchemy import create_engine, literal, select

from src.crud.task import _task_priority_order_clause

from src.models.models import Task, TaskStatus, TaskType
from src.task_manager import TaskManager, _normalize_priority_order


DEFAULT_ORDER = ["all", "merge", "subtitle", "split", "scene", "nvenc_frame_pacing"]


def _make_task(task_id: str, task_type: TaskType) -> Task:
    from datetime import datetime, timezone
    return Task(
        id=task_id,
        type=task_type,
        status=TaskStatus.QUEUED,
        createdAt=datetime.now(timezone.utc).isoformat(),
    )


def _make_settings(order=None):
    s = MagicMock()
    s.task_type_priority = json.dumps(order or DEFAULT_ORDER)
    return s


def test_priority_order_normalizes_legacy_enum_names():
    assert _normalize_priority_order('["SPLIT", "SCENE"]')[:2] == ["split", "scene"]


@pytest.mark.asyncio
async def test_rank_for_task_known_type():
    tm = TaskManager()
    tm.tasks_db["t1"] = _make_task("t1", TaskType.SUBTITLE)
    rank = tm._rank_for_task("t1", DEFAULT_ORDER)
    assert rank == 2  # "subtitle" is index 2 in DEFAULT_ORDER


@pytest.mark.asyncio
async def test_rank_for_task_unknown_task_id():
    tm = TaskManager()
    rank = tm._rank_for_task("missing", DEFAULT_ORDER)
    assert rank == len(DEFAULT_ORDER)  # fallback: lowest priority


@pytest.mark.asyncio
async def test_enqueue_with_priority_puts_tuple():
    tm = TaskManager()
    tm.tasks_db["t1"] = _make_task("t1", TaskType.ALL)
    mock_settings = _make_settings()
    with patch("src.task_manager.get_settings", return_value=mock_settings), \
         patch("src.task_manager.bulk_update_queue_positions") as update_positions:
        await tm._enqueue_with_priority("t1")
    entry = tm.task_queue.get_nowait()
    assert isinstance(entry, tuple)
    assert len(entry) == 3
    rank, _, task_id = entry
    assert task_id == "t1"
    assert rank == 0  # "all" is index 0
    update_positions.assert_called_once_with(["t1"])


@pytest.mark.asyncio
async def test_enqueue_with_priority_persists_all_tasks_in_queue_order():
    tm = TaskManager()
    tm.tasks_db["scene1"] = _make_task("scene1", TaskType.SCENE)
    tm.tasks_db["all1"] = _make_task("all1", TaskType.ALL)
    mock_settings = _make_settings()
    with patch("src.task_manager.get_settings", return_value=mock_settings), \
         patch("src.task_manager.bulk_update_queue_positions") as update_positions:
        await tm._enqueue_with_priority("scene1")
        await tm._enqueue_with_priority("all1")

    assert update_positions.call_args_list[-1].args == (["all1", "scene1"],)


@pytest.mark.asyncio
async def test_enqueue_with_priority_can_defer_position_persistence():
    tm = TaskManager()
    tm.tasks_db["t1"] = _make_task("t1", TaskType.ALL)
    mock_settings = _make_settings()
    with patch("src.task_manager.get_settings", return_value=mock_settings), \
         patch("src.task_manager.bulk_update_queue_positions") as update_positions:
        await tm._enqueue_with_priority("t1", persist_positions=False)

    assert tm.task_queue.get_nowait()[2] == "t1"
    update_positions.assert_not_called()


@pytest.mark.asyncio
async def test_higher_priority_type_dequeued_first():
    tm = TaskManager()
    tm.tasks_db["scene1"] = _make_task("scene1", TaskType.SCENE)
    tm.tasks_db["all1"] = _make_task("all1", TaskType.ALL)
    mock_settings = _make_settings()
    with patch("src.task_manager.get_settings", return_value=mock_settings):
        await tm._enqueue_with_priority("scene1")
        await tm._enqueue_with_priority("all1")
    first = tm.task_queue.get_nowait()
    assert first[2] == "all1"  # ALL has lower rank index = higher priority


@pytest.mark.asyncio
async def test_prefetched_media_task_yields_to_new_higher_priority_task():
    tm = TaskManager()
    older = _make_task("older", TaskType.NVENC_FRAME_PACING)
    split = _make_task("split", TaskType.SPLIT)
    tm.tasks_db.update({older.id: older, split.id: split})
    settings = _make_settings()
    with patch("src.task_manager.bulk_update_queue_positions"):
        await tm._enqueue_with_priority(split.id, priority_order=settings.task_type_priority)
        assert await tm._yield_to_higher_priority_task(older, settings)

    assert tm.task_queue.get_nowait()[2] == split.id
    assert tm.task_queue.get_nowait()[2] == older.id


@pytest.mark.asyncio
async def test_prefetched_media_task_keeps_slot_when_no_higher_rank_waits():
    tm = TaskManager()
    split = _make_task("split", TaskType.SPLIT)
    repair = _make_task("repair", TaskType.NVENC_FRAME_PACING)
    tm.tasks_db.update({split.id: split, repair.id: repair})
    settings = _make_settings()
    with patch("src.task_manager.bulk_update_queue_positions"):
        await tm._enqueue_with_priority(repair.id, priority_order=settings.task_type_priority)
        assert not await tm._yield_to_higher_priority_task(split, settings)
    assert tm.task_queue.qsize() == 1


@pytest.mark.asyncio
async def test_rerank_queue_reorders_by_new_order():
    tm = TaskManager()
    tm.tasks_db["scene1"] = _make_task("scene1", TaskType.SCENE)
    tm.tasks_db["all1"] = _make_task("all1", TaskType.ALL)
    # Enqueue with default order
    mock_settings = _make_settings()
    with patch("src.task_manager.get_settings", return_value=mock_settings):
        await tm._enqueue_with_priority("all1")
        await tm._enqueue_with_priority("scene1")
    # Now rerank with scene first
    reversed_order = ["scene", "split", "subtitle", "merge", "all"]
    with patch("src.task_manager.bulk_update_queue_positions") as update_positions:
        await tm.rerank_queue(reversed_order)
    update_positions.assert_called_once_with(["scene1", "all1"])
    first = tm.task_queue.get_nowait()
    assert first[2] == "scene1"


def test_queued_query_ranks_stored_enum_names():
    with patch("src.crud.task.get_settings", return_value=_make_settings(["split", "scene", "all"])):
        clause = _task_priority_order_clause()
    # SQLAlchemy's enum column stores names; evaluate the same CASE against stored values.
    engine = create_engine("sqlite://")
    with engine.connect() as connection:
        for task_type, expected in ((TaskType.SPLIT, 0), (TaskType.SCENE, 1), (TaskType.ALL, 2)):
            expression = clause._clone()
            expression.value = literal(task_type.name)
            assert connection.execute(select(expression)).scalar_one() == expected
