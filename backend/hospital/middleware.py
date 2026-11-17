from django.http import HttpResponse
from .models import AuthToken, UserProfile

class HospitalCorsAndAuthMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method == "OPTIONS":
            response = HttpResponse(status=200)
            self._add_cors_headers(response)
            return response

        # Attach hospital user if token or header provided
        request.hospital_user = None
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer ") or auth_header.startswith("Token "):
            token_key = auth_header.split(" ", 1)[1].strip()
            token = AuthToken.objects.filter(key=token_key).select_related('user__profile').first()
            if token and hasattr(token.user, 'profile'):
                request.hospital_user = token.user.profile
        elif "X-User-Id" in request.headers:
            try:
                user_id = int(request.headers["X-User-Id"])
                request.hospital_user = UserProfile.objects.filter(id=user_id).first()
            except (ValueError, TypeError):
                pass
        elif "X-User-Role" in request.headers:
            role = request.headers["X-User-Role"].lower()
            request.hospital_user = UserProfile.objects.filter(role=role).first()

        response = self.get_response(request)
        self._add_cors_headers(response)
        return response

    def _add_cors_headers(self, response):
        response["Access-Control-Allow-Origin"] = "*"
        response["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
        response["Access-Control-Allow-Headers"] = (
            "Content-Type, Authorization, X-Requested-With, X-User-Role, X-User-Id"
        )
        response["Access-Control-Max-Age"] = "86400"
