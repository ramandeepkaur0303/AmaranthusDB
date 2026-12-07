from __future__ import annotations

import json

from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login
from django.contrib.auth.decorators import login_required, user_passes_test
from django.db.models import Count
from django.http import HttpRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from genome.models import Chromosome, FunctionalAnnotation, Gene, GenomeAssembly, Species


def render_page(request: HttpRequest, template_name: str, extra_context: dict | None = None):
    context = extra_context or {}
    return render(request, template_name, context)


def home(request: HttpRequest):
    species_qs = Species.objects.annotate(assembly_total=Count("assemblies")).order_by("name")
    species_count = Species.objects.count()
    assembly_count = GenomeAssembly.objects.count()
    gene_count = Gene.objects.count()
    chromosome_count = Chromosome.objects.count()
    context = {
        "species_list": species_qs[:8],
        "species_count": species_count,
        "assembly_count": assembly_count,
        "gene_count": gene_count,
        "chromosome_count": chromosome_count,
        "species_count_display": f"{species_count:,}",
        "assembly_count_display": f"{assembly_count:,}",
        "gene_count_display": f"{gene_count:,}",
        "chromosome_count_display": f"{chromosome_count:,}",
        "recent_updates": NEWS_ITEMS[:3],
    }
    return render(request, "home.html", context)


def about(request: HttpRequest):
    species_qs = Species.objects.annotate(assembly_total=Count("assemblies")).order_by("name")
    context = {
        "species_list": species_qs,
        "species_count": Species.objects.count(),
        "assembly_count": GenomeAssembly.objects.count(),
        "gene_count": Gene.objects.count(),
    }
    return render_page(request, "about.html", context)


def contact(request: HttpRequest):
    return render_page(request, "contact.html")


# GitHub links to the standardised pipelines, shown on the Help page once filled in (empty = not shown yet).
PIPELINE_LINKS = {
    "synteny": "",            # DIAMOND + MCScanX (dotplot, synteny plotter)
    "orthofinder": "",        # OrthoFinder input preparation and run (pangenome, gene ID converter)
    "expression_mapping": "", # study gene ID -> current assembly mapping (DIAMOND reciprocal best hits)
    "coexpression": "",       # co-expression calculation
    "blast": "",              # BLAST database building
}


def help_page(request: HttpRequest):
    return render_page(request, "help.html", {"pipelines": PIPELINE_LINKS})


def contribute(request: HttpRequest):
    return render_page(request, "contribute.html")


def resources(request: HttpRequest):
    return render_page(request, "resources.html")


# One list of database updates, newest first. Used by the News page and the homepage "Recent Updates" box.
NEWS_ITEMS = [
    {"date": "Dec 2026", "title": "Pangenome browser",
     "summary": "35,957 gene families (OrthoFinder orthogroups) across 17 annotated assemblies of 11 species, grouped as core, soft-core, shell and private, by species or by assembly. Search any gene or family ID.",
     "url_name": "genome:pangenome_browser"},
    {"date": "Dec 2026", "title": "Expression Atlas and co-expression",
     "summary": "Four published GEO RNA-seq studies, with study gene IDs from older annotations linked to the current A. palmeri and A. hypochondriacus assemblies. Co-expression search for studies with at least 20 samples.",
     "url_name": "genome:expression_viewer"},
    {"date": "Dec 2026", "title": "Search by function",
     "summary": "Gene search, the homepage search and Pathway Search now find genes by GO term (ID or name), InterPro, PANTHER and protein names from the published annotations.",
     "url_name": "genome:pathway_search"},
    {"date": "Dec 2026", "title": "Gene pages",
     "summary": "Gene pages show the real exon and coding structure of every transcript, a genomic region view with neighbouring genes, and gene IDs converted across assemblies through orthologs.",
     "url_name": "genome:gene_search"},
    {"date": "Dec 2026", "title": "Synteny and dotplot comparisons",
     "summary": "MCScanX dotplots and chromosome-ribbon views for 136 pairs of annotated Amaranthus assemblies.",
     "url_name": "genome:synteny_viewer"},
    {"date": "", "title": "QTL Browser",
     "summary": "Curated QTL, GWAS, bulk-segregant and trait-associated loci can be searched and exported from the QTL Browser.",
     "url_name": "genome:qtl_gwas"},
    {"date": "", "title": "Assembly catalogue",
     "summary": "Species pages group assembly records by project and link to the corresponding NCBI, CoGe or EMBL-ENA records where available.",
     "url_name": "genome:species_list"},
]


def news_list(request: HttpRequest):
    return render_page(request, "news_list.html", {"news_items": NEWS_ITEMS})


def news_detail(request: HttpRequest, slug: str):
    return render_page(request, "news_detail.html", {"slug": slug})


@require_GET
def cart_view(request: HttpRequest):
    items = _cart_items(request)
    if request.GET.get("format") == "json":
        return JsonResponse({"items": items, "cart_count": len(items)})
    return render_page(request, "cart.html", {"cart_items": items})


def _cart_items(request: HttpRequest) -> list[dict]:
    file_labels = {
        "fasta": "Genome FASTA",
        "gff3": "Gene annotation GFF3",
        "protein": "Protein FASTA",
        "cds": "CDS FASTA",
    }
    cart = request.session.get("download_cart", [])
    assembly_ids = [item.get("assembly_id") for item in cart if item.get("assembly_id")]
    assemblies = GenomeAssembly.objects.in_bulk(assembly_ids)
    items = []
    for item in cart:
        assembly_id = item.get("assembly_id")
        file_type = item.get("file_type")
        assembly = assemblies.get(assembly_id)
        if not assembly or file_type not in file_labels:
            continue
        if file_type in {"fasta", "gff3"}:
            download_url = reverse("genome:assembly_file_download", args=[assembly.pk, "genome" if file_type == "fasta" else "gff3"])
        else:
            download_url = f'{reverse("genome:assembly_bulk_download", args=[assembly.pk])}?type={file_type}'
        items.append({
            "assembly_id": assembly.pk,
            "file_type": file_type,
            "label": file_labels[file_type],
            "assembly_name": assembly.full_display_name,
            "species_name": assembly.species.name,
            "download_url": download_url,
        })
    return items


def _read_cart_payload(request: HttpRequest) -> dict:
    if not request.body:
        return {}
    try:
        return json.loads(request.body.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return {}


@require_POST
def cart_add(request: HttpRequest):
    payload = _read_cart_payload(request)
    cart = request.session.get("download_cart", [])
    item = {
        "assembly_id": payload.get("assembly_id"),
        "file_type": payload.get("file_type"),
    }
    if item not in cart:
        cart.append(item)
    request.session["download_cart"] = cart
    return JsonResponse({"ok": True, "cart_count": len(cart)})


@require_POST
def cart_remove(request: HttpRequest):
    payload = _read_cart_payload(request)
    cart = request.session.get("download_cart", [])
    cart = [
        item for item in cart
        if not (
            item.get("assembly_id") == payload.get("assembly_id")
            and item.get("file_type") == payload.get("file_type")
        )
    ]
    request.session["download_cart"] = cart
    return JsonResponse({"ok": True, "cart_count": len(cart)})


@require_POST
def cart_clear(request: HttpRequest):
    request.session["download_cart"] = []
    return JsonResponse({"ok": True, "cart_count": 0})


@require_POST
def cart_checkout(request: HttpRequest):
    items = _cart_items(request)
    request.session["download_cart"] = []
    return JsonResponse({"ok": True, "items": items, "cart_count": 0})


def _auth_payload(request: HttpRequest) -> dict:
    """Login/sign-up data from either a JSON body (header modals) or an ordinary form post (sign-up page)."""
    if request.content_type == "application/json":
        data = _read_cart_payload(request)
        return {k: (v if isinstance(v, str) else "") for k, v in data.items()}
    return request.POST.dict()


@require_POST
def ajax_login(request: HttpRequest):
    data = _auth_payload(request)
    user = authenticate(request, username=data.get("username", "").strip(), password=data.get("password", ""))
    if user is None:
        return JsonResponse({"ok": False, "error": "Invalid username or password."}, status=400)
    login(request, user)
    return JsonResponse({"ok": True})


@require_POST
def ajax_signup(request: HttpRequest):
    from django.contrib.auth.password_validation import validate_password
    from django.core.exceptions import ValidationError

    data = _auth_payload(request)
    username = data.get("username", "").strip()
    email = data.get("email", "").strip()
    password = data.get("password1") or data.get("password", "")
    password2 = data.get("password2", password)

    def fail(message):
        return JsonResponse({"ok": False, "error": message, "errors": {"__all__": message}}, status=400)

    if not username or not password:
        return fail("Username and password are required.")
    if password != password2:
        return fail("The two passwords do not match.")
    user_model = get_user_model()
    if user_model.objects.filter(username__iexact=username).exists():
        return fail("That username is already taken.")
    candidate = user_model(username=username, email=email)
    try:
        validate_password(password, user=candidate)
    except ValidationError as exc:
        return fail(" ".join(exc.messages))
    user = user_model.objects.create_user(username=username, email=email, password=password)
    login(request, user)
    return JsonResponse({"ok": True})


@login_required
def user_profile(request: HttpRequest):
    return render_page(request, "registration/profile.html")


def signup_page(request: HttpRequest):
    if request.method == "POST":
        response = ajax_signup(request)
        if response.status_code == 200:
            messages.success(request, "Account created.")
            return redirect("home")
        try:
            payload = json.loads(response.content.decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            payload = {"error": "Unable to create account."}
        messages.error(request, payload.get("error", "Unable to create account."))
    return render_page(request, "registration/signup.html")


@user_passes_test(lambda user: user.is_staff)
def admin_dashboard(request: HttpRequest):
    context = {
        "species_list": Species.objects.order_by("name")[:50],
        "assemblies": GenomeAssembly.objects.select_related("species").order_by("species__name", "assembly_name")[:50],
        "recent_genes": Gene.objects.select_related("assembly__species", "chromosome").order_by("-gene_id")[:20],
        "gene_count": Gene.objects.count(),
        "chr_count": Chromosome.objects.count(),
        "annotation_count": FunctionalAnnotation.objects.count(),
    }
    return render(request, "admin_dashboard.html", context)


@user_passes_test(lambda user: user.is_staff)
@require_POST
def admin_not_implemented(request: HttpRequest, *args, **kwargs):
    return JsonResponse({"ok": False, "error": "This admin action is not implemented in the recovered project."}, status=501)


def amplicons(request: HttpRequest):
    return render_page(request, "amplicons.html", {"amplicons": []})


def amplicon_detail(request: HttpRequest, run: str):
    return render_page(request, "amplicon_detail.html", {"run": run})
