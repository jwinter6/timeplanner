from django.shortcuts import render


def landing_404(request, exception=None):
    return render(request, "404.html", status=404)
