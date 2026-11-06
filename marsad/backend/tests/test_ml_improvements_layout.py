"""Several faces handed to the embedder channels-last (INFERENCE_MULTI_FACE_CHANNELS_LAST; R-SPEED).

A batch of two faces or more (only a live camera frame makes one: an enrollment photo or a
verification capture is refused unless it holds exactly one face) is laid out channels-last, which
the CPU runs faster. One face keeps the default layout, so every stored vector is computed exactly
as before. These tests pin both halves, the defaults, the wiring from the settings to the worker,
and, with the real stock model, that the two layouts differ by float rounding only.
"""

from dataclasses import dataclass, field

import pytest
import torch
from mrsad_ml import (
    IMAGE_SIZE,
    BatchLayoutConfig,
    EmbedderInfo,
    FaceEmbedder,
    ModelLoader,
    MultiFaceLayoutEmbedder,
    vggface2_cache_path,
)

from app.core.config import Settings
from app.core.inference import WorkerConfig
from app.main import create_app
from tests.conftest import make_settings

INFO = EmbedderInfo(source="vggface2", model_version="a" * 64, dimensions=512, dropped_keys=0)


@dataclass
class RecordingEmbedder:
    """An `Embedder` that keeps what it was given."""

    info: EmbedderInfo = INFO
    received: list[torch.Tensor] = field(default_factory=list)

    def embed(self, crops: torch.Tensor) -> torch.Tensor:
        self.received.append(crops)
        return torch.zeros(crops.shape[0], 512)


def crops(count: int) -> torch.Tensor:
    return (
        torch.rand(count, 3, IMAGE_SIZE, IMAGE_SIZE, generator=torch.Generator().manual_seed(7))
        * 255
    )


def test_one_face_is_handed_over_exactly_as_given() -> None:
    inner = RecordingEmbedder()
    batch = crops(1)
    MultiFaceLayoutEmbedder(inner).embed(batch)
    (received,) = inner.received
    assert received is batch
    assert received.is_contiguous()


@pytest.mark.parametrize("count", [2, 3, 16])
def test_several_faces_go_channels_last_with_the_same_values(count: int) -> None:
    inner = RecordingEmbedder()
    batch = crops(count)
    MultiFaceLayoutEmbedder(inner).embed(batch)
    (received,) = inner.received
    assert received.is_contiguous(memory_format=torch.channels_last)
    assert torch.equal(received, batch)


def test_the_wrapper_keeps_the_models_version() -> None:
    assert MultiFaceLayoutEmbedder(RecordingEmbedder()).info is INFO


def test_the_platform_turns_it_on_and_the_package_default_stays_off() -> None:
    """The API's workers embed several faces channels-last (measured: docs/ML_PIPELINE.md Part 2);
    a ModelLoader built anywhere else keeps the default layout unless asked."""
    assert Settings.model_fields["inference_multi_face_channels_last"].default is True
    assert WorkerConfig.__dataclass_fields__["multi_face_channels_last"].default is True
    assert BatchLayoutConfig().multi_face_channels_last is False


async def test_main_hands_the_setting_to_the_worker() -> None:
    app = create_app(
        make_settings(inference_multi_face_channels_last=True), run_background_tasks=False
    )
    try:
        assert app.state.inference_pool._config.multi_face_channels_last is True
    finally:
        await app.state.sis_client.aclose()
        await app.state.db.dispose()


needs_stock = pytest.mark.skipif(
    vggface2_cache_path() is None,
    reason="stock VGGFace2 weights are not in torch's cache; run the evaluation or the API once",
)


@pytest.mark.model
@needs_stock
def test_the_loader_wraps_the_embedder_only_when_asked() -> None:
    plain = (
        ModelLoader(batch_layout=BatchLayoutConfig(multi_face_channels_last=False))
        .recognition()
        .embedder
    )
    wrapped = (
        ModelLoader(batch_layout=BatchLayoutConfig(multi_face_channels_last=True))
        .recognition()
        .embedder
    )
    assert isinstance(plain, FaceEmbedder)
    assert isinstance(wrapped, MultiFaceLayoutEmbedder)
    assert wrapped.info.model_version == plain.info.model_version


@pytest.mark.model
@needs_stock
def test_with_the_real_model_the_layouts_differ_by_rounding_only() -> None:
    embedder = FaceEmbedder.stock_vggface2(torch_threads=2)
    fast = MultiFaceLayoutEmbedder(embedder)
    one, several = crops(1), crops(5)
    assert torch.equal(
        fast.embed(one), embedder.embed(one)
    )  # bit for bit: stored vectors unchanged
    difference = (fast.embed(several) - embedder.embed(several)).abs().max().item()
    assert difference < 1e-5
