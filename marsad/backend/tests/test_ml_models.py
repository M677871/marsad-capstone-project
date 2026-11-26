import os
from pathlib import Path

import pytest
import torch
from mrsad_ml import (
    EMBEDDING_DIMENSIONS,
    IMAGE_SIZE,
    FaceEmbedder,
    ModelUnavailableError,
    file_sha256,
    vggface2_cache_path,
)

CHECKPOINT = Path(
    os.environ.get(
        "FACE_CHECKPOINT_PATH",
        Path(__file__).resolve().parents[2] / "ML" / "finetuned_facenet_arcface_final.pth",
    )
)

STOCK_CACHE = vggface2_cache_path()

pytestmark = pytest.mark.model

needs_finetuned = pytest.mark.skipif(
    not CHECKPOINT.is_file(),
    reason=(
        f"fine-tuned checkpoint not found at {CHECKPOINT} — it is gitignored, so copy it into "
        "marsad/ML/ to run these"
    ),
)
needs_stock = pytest.mark.skipif(
    STOCK_CACHE is None,
    reason=(
        "stock VGGFace2 weights are not in torch's cache — run the evaluation once, or start "
        "the API, to download them"
    ),
)


@pytest.fixture(scope="module")
def embedder() -> FaceEmbedder:
    return FaceEmbedder.from_checkpoint(CHECKPOINT, torch_threads=2)


@needs_finetuned
def test_the_checkpoint_loads_strictly_after_dropping_only_the_classifier(
    embedder: FaceEmbedder,
) -> None:
    """The load itself is the assertion: `strict=True` raises on any other mismatch."""
    assert embedder.info.source == "finetuned"
    assert embedder.info.dropped_keys == 2


@needs_finetuned
def test_model_version_is_the_checkpoint_hash_and_fits_the_column(embedder: FaceEmbedder) -> None:
    version = embedder.info.model_version
    assert version == file_sha256(CHECKPOINT)
    assert len(version) == 64


def test_embeddings_are_512_d_unit_vectors(embedder: FaceEmbedder) -> None:
    vectors = embedder.embed(torch.rand(4, 3, IMAGE_SIZE, IMAGE_SIZE) * 255)
    assert vectors.shape == (4, EMBEDDING_DIMENSIONS)
    assert torch.allclose(vectors.norm(dim=1), torch.ones(4), atol=1e-5)


@needs_finetuned
def test_the_same_input_always_gives_the_same_vector(embedder: FaceEmbedder) -> None:
    """Inference must not drift between calls: dropout/batch-norm in training mode would."""
    batch = torch.rand(2, 3, IMAGE_SIZE, IMAGE_SIZE) * 255
    assert torch.equal(embedder.embed(batch), embedder.embed(batch))


@needs_finetuned
def test_different_inputs_give_different_vectors(embedder: FaceEmbedder) -> None:
    vectors = embedder.embed(torch.rand(2, 3, IMAGE_SIZE, IMAGE_SIZE) * 255)
    assert float((vectors[0] * vectors[1]).sum()) < 0.999


@needs_finetuned
def test_an_image_of_the_wrong_shape_is_refused(embedder: FaceEmbedder) -> None:
    with pytest.raises(ValueError, match="expected"):
        embedder.embed(torch.rand(1, 3, 64, 64) * 255)


@needs_finetuned
def test_a_checkpoint_for_a_different_architecture_is_fatal(tmp_path: Path) -> None:
    """The whole point of the strict load: a wrong file fails loudly rather than loading."""
    state = torch.load(CHECKPOINT, map_location="cpu", weights_only=True)
    broken = {key: value for key, value in state.items() if not key.startswith("conv2d_1a")}
    path = tmp_path / "broken.pth"
    torch.save(broken, path)

    with pytest.raises(ModelUnavailableError, match="does not match InceptionResnetV1"):
        FaceEmbedder.from_checkpoint(path)


@needs_finetuned
def test_an_unexpected_extra_key_is_also_fatal(tmp_path: Path) -> None:
    """Only `logits.*` may be dropped; anything else unexpected means the wrong file."""
    state = dict(torch.load(CHECKPOINT, map_location="cpu", weights_only=True))
    state["something.unexpected"] = torch.zeros(1)
    path = tmp_path / "extra.pth"
    torch.save(state, path)

    with pytest.raises(ModelUnavailableError, match="does not match InceptionResnetV1"):
        FaceEmbedder.from_checkpoint(path)


@needs_finetuned
def test_a_missing_checkpoint_says_where_it_looked(tmp_path: Path) -> None:
    with pytest.raises(ModelUnavailableError, match="FACE_CHECKPOINT_PATH"):
        FaceEmbedder.from_checkpoint(tmp_path / "absent.pth")


@needs_finetuned
def test_a_file_that_is_not_a_state_dict_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "not-a-model.pth"
    torch.save({"epoch": 3, "notes": "no tensors here"}, path)
    with pytest.raises(ModelUnavailableError, match="not a state_dict"):
        FaceEmbedder.from_checkpoint(path)


@needs_finetuned
def test_normalisation_matches_training(embedder: FaceEmbedder) -> None:
    """Training used `Normalize(0.5, 0.5)` over `ToTensor()`, i.e."""
    crops = torch.rand(1, 3, IMAGE_SIZE, IMAGE_SIZE) * 255
    expected = (crops / 255.0 - 0.5) / 0.5
    manual = torch.nn.functional.normalize(
        embedder._model(expected),
        p=2,
        dim=1,
    )
    assert torch.allclose(embedder.embed(crops), manual, atol=1e-6)


@needs_stock
def test_stock_vggface2_loads_and_produces_unit_vectors() -> None:
    stock = FaceEmbedder.stock_vggface2(torch_threads=2)
    assert stock.info.source == "vggface2"
    vectors = stock.embed(torch.rand(3, 3, IMAGE_SIZE, IMAGE_SIZE) * 255)
    assert vectors.shape == (3, EMBEDDING_DIMENSIONS)
    assert torch.allclose(vectors.norm(dim=1), torch.ones(3), atol=1e-5)


@needs_stock
def test_stock_model_version_is_a_real_hash_of_the_cached_weights() -> None:
    stock = FaceEmbedder.stock_vggface2()
    assert stock.info.model_version == file_sha256(STOCK_CACHE)
    assert len(stock.info.model_version) == 64


@needs_stock
@needs_finetuned
def test_the_two_models_have_different_versions_and_disagree(embedder: FaceEmbedder) -> None:
    """Why re-enrollment is mandatory after a checkpoint change (D-ML-7)."""
    stock = FaceEmbedder.stock_vggface2()
    assert stock.info.model_version != embedder.info.model_version

    crops = torch.rand(1, 3, IMAGE_SIZE, IMAGE_SIZE) * 255
    across = float((embedder.embed(crops)[0] * stock.embed(crops)[0]).sum())
    assert abs(across) < 0.9
