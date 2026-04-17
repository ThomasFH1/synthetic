"""SimpleITK-backed image loading helpers."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from numpy.typing import NDArray


def _require_simpleitk() -> Any:
    try:
        import SimpleITK as sitk
    except ImportError as error:  # pragma: no cover - depends on environment
        raise ImportError(
            "SimpleITK is required for CT and mask IO. Install project dependencies first."
        ) from error
    return sitk


@dataclass(frozen=True, slots=True)
class VolumeInfo:
    """Image metadata used for validation and reporting."""

    path: Path
    dimension: int
    size_xyz: tuple[int, ...]
    spacing_xyz: tuple[float, ...]
    origin_xyz: tuple[float, ...]
    direction: tuple[float, ...]
    orientation: str
    pixel_type: str


def read_image(path: str | Path) -> Any:
    """Read an image volume from disk."""

    sitk = _require_simpleitk()
    return sitk.ReadImage(str(Path(path)))


def read_mask(path: str | Path) -> Any:
    """Read a segmentation mask volume from disk."""

    return read_image(path)


def image_to_array(image: Any) -> NDArray[Any]:
    """Convert a SimpleITK image to a NumPy array in z, y, x order."""

    sitk = _require_simpleitk()
    return sitk.GetArrayFromImage(image)


def load_volume_info(path: str | Path) -> VolumeInfo:
    """Read only the metadata needed for validation."""

    sitk = _require_simpleitk()
    image = read_image(path)
    dimension = int(image.GetDimension())
    direction = tuple(float(value) for value in image.GetDirection())
    orientation = (
        str(sitk.DICOMOrientImageFilter_GetOrientationFromDirectionCosines(direction))
        if dimension == 3
        else f"unsupported_{dimension}d"
    )

    return VolumeInfo(
        path=Path(path).resolve(),
        dimension=dimension,
        size_xyz=tuple(int(value) for value in image.GetSize()),
        spacing_xyz=tuple(float(value) for value in image.GetSpacing()),
        origin_xyz=tuple(float(value) for value in image.GetOrigin()),
        direction=direction,
        orientation=orientation,
        pixel_type=str(image.GetPixelIDTypeAsString()),
    )
