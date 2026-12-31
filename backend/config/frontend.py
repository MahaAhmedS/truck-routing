from django.conf import settings
from django.http import FileResponse, Http404, HttpRequest


def index(request: HttpRequest, **kwargs) -> FileResponse:
    """The single-page app. React Router reads the rest of the URL."""
    page = settings.FRONTEND_DIST / "index.html"
    if not page.is_file():
        raise Http404
    response = FileResponse(page.open("rb"), content_type="text/html")
    response["Cache-Control"] = "no-cache"
    return response
