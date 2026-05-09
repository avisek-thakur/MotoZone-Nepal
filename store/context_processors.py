from .models import Category

def base_context(request):
    """Makes all_categories available in every template automatically"""
    return {
        'all_categories': Category.objects.all()
    }
