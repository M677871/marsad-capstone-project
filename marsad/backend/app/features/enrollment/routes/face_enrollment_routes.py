"""Route table: each path mapped to its handler in face_enrollment_controller."""

from fastapi import APIRouter

from app.features.enrollment.controllers import face_enrollment_controller
from app.features.enrollment.dto import EnrollmentResponse, VerificationResponse

router = APIRouter(tags=["enrollment"])

router.add_api_route(
    "/students/{student_id}/face-enrollment",
    face_enrollment_controller.create_face_enrollment,
    methods=["POST"],
    response_model=EnrollmentResponse,
    status_code=201,
)
router.add_api_route(
    "/students/{student_id}/face-enrollment/verify",
    face_enrollment_controller.verify_face_enrollment,
    methods=["POST"],
    response_model=VerificationResponse,
)
router.add_api_route(
    "/students/{student_id}/face-enrollment",
    face_enrollment_controller.delete_face_enrollment,
    methods=["DELETE"],
    status_code=204,
)
