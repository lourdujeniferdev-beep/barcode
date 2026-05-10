from django.shortcuts import render
from django.template.loader import render_to_string
try:
    from xhtml2pdf import pisa
except ImportError:  # Optional dependency for PDF export only
    pisa = None
from django.http import HttpResponse
from .models import Bill, BillItem
from django.utils.timezone import now
from django.db.models import Sum, Count, Q
from rest_framework import status
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from django.contrib.auth.hashers import check_password, make_password
from rest_framework_simplejwt.tokens import RefreshToken
from .models import Product, Role, User, ProductCategory, Organization
from .serializers import ProductSerializer, RoleSerializer, UserSerializer, ProductCategorySerializer, OrganizationSerializer
from rest_framework.permissions import IsAuthenticated
from rest_framework_simplejwt.authentication import JWTAuthentication
import random, string, re
from django.utils import timezone   
from datetime import timedelta
from django.core.mail import send_mail
from django.http import JsonResponse
import json
from django.forms.models import model_to_dict
from .authentication import MyAppJWTAuthentication
from .models import Customer
from .serializers import CustomerSerializer
from .models import StoreProfile, Organization
from .serializers import StoreProfileSerializer
from .serializers import BillSerializer
# from .models import Transaction
# from .serializers import TransactionSerializer





ROLE_NAME_TO_ID = {
    "ADMIN": 1,
    "USER": 2,
    "MANAGER":3,
    "TRAINEE":4
}


# Generic Response Helpers
def error_response(message, status_code):
    return Response({
        "success": False,
        "message": message,
    }, status=status_code)


def get_serializer_error_message(errors):
    email_errors = errors.get('email')
    if email_errors:
        for error in email_errors:
            error_text = str(error)
            if 'already exists' in error_text.lower() or 'unique' in error_text.lower():
                return "Email already exists"
            if 'valid email address' in error_text.lower():
                return "Enter a valid email address"
        return str(email_errors[0])

    field_name_map = {
        'name': 'name',
        'password': 'password',
        'role_id': 'role',
        'name': 'name',
    }

    for field, label in field_name_map.items():
        field_errors = errors.get(field)
        if field_errors:
            return f"{label}: {field_errors[0]}"

    for field_errors in errors.values():
        if field_errors:
            return str(field_errors[0])

    return "Invalid request data"


def serializer_error_response(serializer):
    return Response({
        "success": False,
        "message": get_serializer_error_message(serializer.errors),
        "errors": serializer.errors,
    }, status=status.HTTP_400_BAD_REQUEST)


# Success Response Builder
def success_response(payload, *, status_code=status.HTTP_200_OK):
    body = {"success": True}
    body.update(payload)
    return Response(body, status=status_code)


# User Response Formatting
def get_response_role(user):
    return user.get_role_id_display().upper()


def format_user_data(user):
    return {
        "id": str(user.id),
        "name": user.name,
        "email": user.email,
        "phone": user.phone,
        "role": get_response_role(user),
        "organization_id": user.organization.id if user.organization else user.organization_id,
    }


def success_user_response(user, *, status_code=status.HTTP_200_OK, message=None):
    body = {
        "success": True,
        "user": format_user_data(user),
    }
    if message:
        body["message"] = message
    return Response(body, status=status_code)


def format_product_data(product):
    return {
        "id": str(product.id),
        "name": product.name,
        "category": product.category.category_name if product.category else None,
        "price": product.price,
        "sale_price": product.sale_price,
        "stockQuantity": product.stock_quantity,
        "expiryDate": product.expiry_date.strftime('%Y-%m-%d') if product.expiry_date else None,
        "Gst": product.Gst,
        "description": product.description,
        "productimageurl": product.productimageurl,
        "productCode": product.product_code,
        "organization_id": product.organization_id
    }

def success_product_response(product, *, status_code=status.HTTP_200_OK, message=None):
    body = {
        "success": True,
        "product": format_product_data(product),
    }
    if message:
        body["message"] = message
    return Response(body, status=status_code)


# Role Parsing Helpers
def get_role_id_from_request(data, *, partial=False):
    role_id = data.get('role_id')
    if role_id is not None and role_id != '':
        try:
            role_id_value = int(role_id)
        except (TypeError, ValueError):
            raise ValueError("role_id must be 1 or 2")

        if role_id_value not in (1, 2, 3, 4):
            raise ValueError("role_id must be 1 or 2")
        return role_id_value

    role = data.get('role')
    if role is None:
        if partial:
            return None
        return 2

    try:
        numeric_role_value = int(role)
    except (TypeError, ValueError):
        numeric_role_value = None

    if numeric_role_value is not None:
        if numeric_role_value not in (1, 2, 3, 4):
            raise ValueError("role must be 1 or 2")
        return numeric_role_value

    role_value = str(role).strip().upper()
    if role_value not in ROLE_NAME_TO_ID:
        raise ValueError("role must be 1 or 2")
    return ROLE_NAME_TO_ID[role_value]


# JWT Token Builder
def build_tokens(user):
    refresh = RefreshToken.for_user(user)  

    refresh['role'] = get_response_role(user)

    access = refresh.access_token
    access['role'] = get_response_role(user)

    return {
        'access': str(access),
        'refresh': str(refresh),
    }


# Database Lookup Helpers
def get_user_or_404(pk):
    try:
        return User.objects.get(pk=pk, is_deleted=False)
    except User.DoesNotExist:
        return None


def get_role_or_404(pk):
    try:
        return Role.objects.get(pk=pk, is_deleted=False)
    except Role.DoesNotExist:
        return None


def get_product_or_404(pk):
    try:
        return Product.objects.get(pk=pk)
    except Product.DoesNotExist:
        return None


def get_category_or_404(pk):
    try:
        return ProductCategory.objects.get(pk=pk, is_deleted=False)
    except ProductCategory.DoesNotExist:
        return None 


def get_organization_or_404(pk):
    try:
        return Organization.objects.get(pk=pk, is_deleted=False)
    except Organization.DoesNotExist:
        return None


# User List Response
def list_users(request):
    users = User.objects.filter(is_deleted=False, is_active=True)
    
    org_id = request.GET.get('organization_id')
    user_id = request.GET.get('userid')
    
    if org_id:
        users = users.filter(organization_id=org_id)
    if user_id:
        users = users.filter(id=user_id)
        
    return Response({
        "success": True,
        "users": [format_user_data(user) for user in users],
    })


# Product Dashboard Page
def product_dashboard(request):
    return render(request, 'index.html')


# Product List Formatter
def format_product_list_response(products):
    serializer = ProductSerializer(products, many=True)
    return success_response({
        "count": len(serializer.data),
        "products": serializer.data,
    })


# User Payload Builder
def build_user_payload(data, *, partial=False, user=None, request=None):
    payload = {}

    field_map = {
        'name': 'name',
        'email': 'email',
        'phone': 'phone',
    }
    for source, target in field_map.items():
        value = data.get(source) or (data.get('name') if source == 'name' else None)
        if partial:
            if value is not None:
                payload[target] = value
        else:
            payload[target] = value

    is_active = data.get('is_active')
    if partial:
        if is_active is not None:
            payload['is_active'] = is_active
    elif user is not None:
        payload['is_active'] = is_active if is_active is not None else user.is_active

    password = data.get('password')
    if partial:
        if password:
            # Ensure password is a string
            if not isinstance(password, str):
                raise ValueError("password must be a string")
            payload['password'] = make_password(password)
    else:
        if password:
            # Ensure password is a string
            if not isinstance(password, str):
                raise ValueError("password must be a string")
            payload['password'] = make_password(password)
        else:
            payload['password'] = user.password if user is not None else None

    role_id = get_role_id_from_request(data, partial=partial)
    if partial:
        if role_id is not None:
            payload['role_id'] = role_id
    else:
        payload['role_id'] = role_id

    organization_value = data.get('organization_id') or data.get('organization')
    if organization_value:
        payload['organization'] = str(organization_value)
    elif not partial:
        # Fallback to request user's organization if authenticated
        if request and request.user and not request.user.is_anonymous:
            # Safely check for organization_id
            org_id = getattr(request.user, 'organization_id', None)
            if org_id:
                payload['organization'] = org_id
            else:
                payload['organization'] = None
        else:
            payload['organization'] = None

    return payload


# Save Helpers
def save_user(serializer, *, status_code=status.HTTP_200_OK, message=None):
    if not serializer.is_valid():
        return serializer_error_response(serializer)
    user = serializer.save()
    return success_user_response(user, status_code=status_code, message=message)


def save_product(serializer, *, status_code=status.HTTP_200_OK):
    if not serializer.is_valid():
        return serializer_error_response(serializer)
    product = serializer.save()
    return success_response(
        {"product": format_product_data(product)},
        status_code=status_code,
    )


def save_role(serializer, *, status_code=status.HTTP_200_OK):
    if not serializer.is_valid():
        return serializer_error_response(serializer)
    role = serializer.save()
    return success_response(
        {"role": RoleSerializer(role).data},
        status_code=status_code,
    )


# User Create Handler
def handle_user_create(data, request=None):
    data = data.copy()
    if not data.get('name') or not data.get('email') or not data.get('password'):
        return error_response("name, email and password are required", status.HTTP_400_BAD_REQUEST)

    try:
        payload = build_user_payload(data, request=request)
    except ValueError as exc:
        return error_response(str(exc), status.HTTP_400_BAD_REQUEST)

    serializer = UserSerializer(data=payload)
    return save_user(
        serializer,
        status_code=status.HTTP_201_CREATED,
        message="User registered successfully",
    )


# Role GET ALL + POST
@api_view(['GET', 'POST'])
@authentication_classes([JWTAuthentication])
@permission_classes([IsAuthenticated])
def role_list(request):
    if request.method == 'GET':
        roles = Role.objects.filter(is_deleted=False).order_by('id')
        return success_response({
            "count": roles.count(),
            "roles": RoleSerializer(roles, many=True).data,
        })

    serializer = RoleSerializer(data=request.data)
    return save_role(serializer, status_code=status.HTTP_201_CREATED)


# Role Detail API
@api_view(['GET', 'PUT', 'PATCH', 'DELETE'])
@authentication_classes([JWTAuthentication])
@permission_classes([IsAuthenticated])
def role_detail(request, pk):
    role = get_role_or_404(pk)
    if role is None:
        return error_response("Role not found", status.HTTP_404_NOT_FOUND)

    if request.method == 'GET':
        return success_response({"role": RoleSerializer(role).data})

    if request.method in ['PUT', 'PATCH']:
        serializer = RoleSerializer(role, data=request.data, partial=request.method == 'PATCH')
        return save_role(serializer)

    role.soft_delete()
    return success_response({"message": "Role deleted successfully"})


# Product GET ALL + POST
@api_view(['GET', 'POST'])
@authentication_classes([JWTAuthentication])
@permission_classes([IsAuthenticated])
def products_list(request):
    org_id = request.GET.get('organization_id')

    products = Product.objects.all()

    if org_id:
        products = products.filter(organization_id=org_id)

    return Response({
        "success": True,
        "count": products.count(),
        "products": [format_product_data(product) for product in products]
    })


# Product Detail API
@api_view(['GET', 'PUT', 'PATCH', 'DELETE'])
@authentication_classes([JWTAuthentication])
@permission_classes([IsAuthenticated])
def product_detail(request, pk):
    product = get_product_or_404(pk)
    if product is None:
        return error_response("Product not found", status.HTTP_404_NOT_FOUND)

    if request.method == 'GET':
        return success_product_response(product)

    if request.method in ['PUT', 'PATCH']:
        serializer = ProductSerializer(product, data=request.data, partial=request.method == 'PATCH')
        return save_product(serializer)

    product.delete()
    return success_response({"message": "Product deleted successfully"})


# User GET ALL + POST
@api_view(['GET', 'POST'])
@authentication_classes([JWTAuthentication])
@permission_classes([IsAuthenticated])
def users_list(request):

    # GET: Fetch users
    if request.method == 'GET':

        org_id = request.GET.get('organization_id')
        user_id = request.GET.get('user_id')

        users = User.objects.filter(
            is_deleted=False,
            is_active=True
        ).distinct()

        # Filter by organization
        if org_id:
            users = users.filter(organization_id=org_id)

        # Filter specific user
        if user_id:
            users = users.filter(id=user_id)

        serializer = UserSerializer(users, many=True)

        return Response({
            "success": True,
            "count": len(serializer.data),
            "users": serializer.data
        }, status=status.HTTP_200_OK)


    # POST: Create user
    if request.method == 'POST':

        serializer = UserSerializer(data=request.data)

        if serializer.is_valid():
            serializer.save()
            return Response({
                "success": True,
                "message": "User created successfully",
                "user": serializer.data
            }, status=status.HTTP_201_CREATED)

        return Response({
            "success": False,
            "errors": serializer.errors
        }, status=status.HTTP_400_BAD_REQUEST)


@api_view(['GET', 'PUT', 'PATCH', 'DELETE'])
@authentication_classes([JWTAuthentication])
@permission_classes([IsAuthenticated])
def my_organization_users(request, org_id):

    current_user = request.user

    #Check if logged-in user has organization
    if not current_user.organization_id:
        return Response({
            "success": False,
            "message": "User has no organization"
        }, status=400)

    #Security check
    if org_id != current_user.organization_id:
        return Response({
            "success": False,
            "message": "You are not allowed to access this organization"
        }, status=403)

    # GET: Fetch users
    if request.method == 'GET':
        users = User.objects.filter(
            organization_id=current_user.organization_id,
            is_deleted=False,
            is_active=True
        ).distinct()

        return Response({
            "success": True,
            "organization_id": current_user.organization_id,
            "count": users.count(),
            "users": [format_user_data(user) for user in users]
        }, status=200)

    # PUT, PATCH, DELETE: User Actions
    if request.method in ['PUT', 'PATCH', 'DELETE']:
        target_id = request.data.get('user_id') or request.data.get('id') or request.data.get('userId')
        if not target_id:
            return Response({"success": False, "message": "user_id is required in the request body"}, status=400)

        try:
            target_user = User.objects.get(
                id=target_id,
                organization_id=current_user.organization_id,
                is_deleted=False
            )
        except User.DoesNotExist:
            return Response({"success": False, "message": "User not found in your organization"}, status=404)

        if request.method == 'DELETE':
            if target_user.id == current_user.id:
                 return Response({"success": False, "message": "Cannot delete yourself"}, status=400)
            
            target_user.is_deleted = True
            target_user.save()
            return Response({"success": True, "message": "User deleted successfully"}, status=200)

        # PUT or PATCH
        serializer = UserSerializer(
            target_user, 
            data=request.data, 
            partial=(request.method == 'PATCH')
        )
        if serializer.is_valid():
            serializer.save()
            return Response({
                "success": True,
                "message": f"User {'updated' if request.method == 'PUT' else 'patched'} successfully",
                "user": serializer.data
            }, status=200)

        return Response({"success": False, "errors": serializer.errors}, status=400)

    return Response({"success": False, "message": "Invalid request method"}, status=405)


@api_view(['GET', 'POST', 'PUT', 'PATCH', 'DELETE'])
@authentication_classes([JWTAuthentication])
@permission_classes([IsAuthenticated])
def my_organization_products(request, org_id, pk=None):

    current_user = request.user

    #Check organization
    if not current_user.organization_id:
        return Response({"success": False, "message": "User has no organization"}, status=400)

    if org_id != current_user.organization_id:
        return Response({"success": False, "message": "Access denied"}, status=403)

    # GET (List OR Single)
    if request.method == 'GET':

        if pk:
            product = Product.objects.filter(
                id=pk,
                organization_id=current_user.organization_id,
                is_deleted=False
            ).first()

            if not product:
                return Response({"success": False, "message": "Product not found"}, status=404)

            return Response({
                "success": True,
                "product": format_product_data(product)
            })

        # List
        products = Product.objects.filter(
            organization_id=current_user.organization_id,
            is_deleted=False
        )

        return Response({
            "success": True,
            "count": products.count(),
            "products": [format_product_data(p) for p in products]
        })
    
    # POST (Create)
    if request.method == 'POST':
        data = request.data.copy()
        data['organization'] = current_user.organization_id

        serializer = ProductSerializer(data=data, context={'request': request})

        if serializer.is_valid():
            serializer.save()
            return Response({
                "success": True,
                "message": "Product created successfully",
                "product": serializer.data
            }, status=201)

        return Response({"success": False, "errors": serializer.errors}, status=400)

    # PUT / PATCH / DELETE (Single)
    if not pk:
        return Response({"success": False, "message": "Product ID required in URL"}, status=400)

    product = Product.objects.filter(
        id=pk,
        organization_id=current_user.organization_id,
        is_deleted=False
    ).first()

    if not product:
        return Response({"success": False, "message": "Product not found"}, status=404)

    # DELETE
    if request.method == 'DELETE':
        product.soft_delete()
        return Response({"success": True, "message": "Deleted successfully"})

    # PUT / PATCH
    serializer = ProductSerializer(
        product,
        data=request.data,
        partial=(request.method == 'PATCH'),
        context={'request': request}
    )

    if serializer.is_valid():
        serializer.save()
        return Response({
            "success": True,
            "message": "Product updated successfully",
            "product": serializer.data
        })

    return Response({"success": False, "errors": serializer.errors}, status=400)


@api_view(['GET', 'POST'])
@authentication_classes([JWTAuthentication])
@permission_classes([IsAuthenticated])
def my_organization_categories(request, org_id, pk=None):
    current_user = request.user

    if not current_user.organization_id:
        return Response({
            "success": False,
            "message": "User has no organization"
        }, status=status.HTTP_400_BAD_REQUEST)

    if org_id != current_user.organization_id:
        return Response({
            "success": False,
            "message": "Access denied"
        }, status=status.HTTP_403_FORBIDDEN)

    try:
        organization = Organization.objects.get(id=org_id, is_deleted=False)
    except Organization.DoesNotExist:
        return Response({
            "success": False,
            "message": "Organization not found"
        }, status=status.HTTP_404_NOT_FOUND)

    categories = ProductCategory.objects.filter(
        organization=organization,
        is_deleted=False
    ).order_by('id')

    if request.method == 'POST':
        data = request.data.copy()
        data['organization'] = organization.id

        serializer = ProductCategorySerializer(data=data)
        if not serializer.is_valid():
            return serializer_error_response(serializer)

        category = serializer.save()
        return Response({
            "success": True,
            "message": "Category created successfully",
            "category": ProductCategorySerializer(category).data
        }, status=status.HTTP_201_CREATED)

    if pk is not None:
        category = categories.filter(pk=pk).first()
        if category is None:
            return Response({
                "success": False,
                "message": "Category not found"
            }, status=status.HTTP_404_NOT_FOUND)
        return Response({
            "success": True,
            "category": ProductCategorySerializer(category).data
        }, status=status.HTTP_200_OK)

    serializer = ProductCategorySerializer(categories, many=True)
    return Response({
        "success": True,
        "count": categories.count(),
        "categories": serializer.data
    }, status=status.HTTP_200_OK)


# User Detail API
@api_view(['GET', 'PUT', 'PATCH', 'DELETE'])
@authentication_classes([JWTAuthentication])
@permission_classes([IsAuthenticated])
def user_detail(request, pk):
    user = get_user_or_404(pk)
    if user is None:
        return error_response("User not found", status.HTTP_404_NOT_FOUND)

    if request.method == 'GET':
        return success_user_response(user)

    if request.method in ['PUT', 'PATCH']:
        is_partial = request.method == 'PATCH'
        data = request.data.copy()

        if not is_partial and (not data.get('name') or not data.get('email')):
            return error_response("name and email are required", status.HTTP_400_BAD_REQUEST)

        try:
            payload = build_user_payload(data, partial=is_partial, user=user, request=request)
        except ValueError as exc:
            return error_response(str(exc), status.HTTP_400_BAD_REQUEST)

        serializer = UserSerializer(user, data=payload, partial=is_partial)
        return save_user(serializer)

    user.soft_delete()
    return success_response({"message": "User deleted successfully"})


# User Summary API
def user_summary_list(request):
    return list_users(request)


# Registration API
@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def register_user(request):
    data = request.data.copy()
    org_name = data.get('organizationName')
    
    if org_name:
        org = Organization.objects.filter(organizationName__iexact=org_name).first()
        if not org:
            org = Organization.objects.create(
                organizationName=org_name,
                organizationType=data.get('organizationType'),
                numberOfEmployees=data.get('numberOfEmployees', '1-10'),
                Address=data.get('Address')
            )
        data['organization'] = org.id
        
    return handle_user_create(data, request=request)


# Login API
@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def login_user(request):
    email = request.data.get('email')
    password = request.data.get('password')

    try:
        user = User.objects.get(email=email, is_deleted=False)
    except User.DoesNotExist:
        return error_response("User not found", status.HTTP_404_NOT_FOUND)

    if not check_password(password, user.password):
        return error_response("Invalid password", status.HTTP_400_BAD_REQUEST)

    tokens = build_tokens(user)
    return Response({
        "success": True,
        "access_token": tokens['access'],
        "refresh_token": tokens['refresh'],
        "user": format_user_data(user),
    })


# Category GET ALL + POST API
@api_view(['GET', 'POST'])
@authentication_classes([JWTAuthentication])
@permission_classes([IsAuthenticated])
def category_list(request):
    if request.method == 'GET':
        categories = ProductCategory.objects.filter(is_deleted=False).order_by('id')
        return success_response({
            "count": categories.count(),
            "categories": ProductCategorySerializer(categories, many=True).data,
        })

    serializer = ProductCategorySerializer(data=request.data)
    if not serializer.is_valid():
        return serializer_error_response(serializer)
    category = serializer.save()
    return success_response(
        {"category": ProductCategorySerializer(category).data},
        status_code=status.HTTP_201_CREATED,
    )


# Category Detail API
@api_view(['GET', 'PUT', 'PATCH', 'DELETE'])
@authentication_classes([JWTAuthentication])
@permission_classes([IsAuthenticated])
def category_detail(request, pk):
    category = get_category_or_404(pk)
    if category is None:
        return error_response("Category not found", status.HTTP_404_NOT_FOUND)

    if request.method == 'GET':
        return success_response({"category": ProductCategorySerializer(category).data})

    if request.method in ['PUT', 'PATCH']:
        serializer = ProductCategorySerializer(category, data=request.data, partial=request.method == 'PATCH')
        if not serializer.is_valid():
            return serializer_error_response(serializer)
        category = serializer.save()
        return success_response({"category": ProductCategorySerializer(category).data})

    category.soft_delete()
    return success_response({"message": "Category deleted successfully"})


# Organization GET ALL + POST API
@api_view(['GET', 'POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def organization_list(request):
    if request.method == 'GET':
        organizations = Organization.objects.filter(is_deleted=False).order_by('id')
        return success_response({
            "count": organizations.count(),
            "organizations": OrganizationSerializer(organizations, many=True).data,
        })

    serializer = OrganizationSerializer(data=request.data)
    if not serializer.is_valid():
        return serializer_error_response(serializer)
    organization = serializer.save()

    StoreProfile.objects.create(
        organization=organization,
        store_name=request.data.get("store_name") or organization.organizationName,
        store_address=request.data.get("store_address") or organization.Address or "",
        gst_number=request.data.get("gst_number") or organization.gst_number or "",
    )   
    return success_response(
        {"organization": OrganizationSerializer(organization).data},
        status_code=status.HTTP_201_CREATED,
    )


# Organization Detail API
@api_view(['GET', 'PUT', 'PATCH', 'DELETE'])
@authentication_classes([])
@permission_classes([AllowAny])
def organization_detail(request, pk):
    organization = get_organization_or_404(pk)
    if organization is None:
        return error_response("Organization not found", status.HTTP_404_NOT_FOUND)

    if request.method == 'GET':
        org_data = OrganizationSerializer(organization).data
        users = User.objects.filter(
            organization=organization,
            is_deleted=False,
            is_active=True
        ).distinct()
        org_data['users'] = [format_user_data(u) for u in users]
        return success_response({"organization": org_data})

    if request.method in ['PUT', 'PATCH']:
        serializer = OrganizationSerializer(organization, data=request.data, partial=request.method == 'PATCH')
        if not serializer.is_valid():
            return serializer_error_response(serializer)
        organization = serializer.save()
        return success_response({"organization": OrganizationSerializer(organization).data})

    organization.soft_delete()
    return success_response({"message": "Organization deleted successfully"})   


# FORGOT PASSWORD API
@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def forgot_password(request):
    email = request.data.get('email')

    if not email:
        return error_response("Email is required", 400)

    #Check user exists
    try:
        user = User.objects.get(email=email, is_deleted=False)
    except User.DoesNotExist:
        return error_response("Email not registered", 404)

    #Generate temporary password
    current_password = ''.join(random.choices(string.ascii_letters + string.digits, k=8))

    #Expiry 15 minutes
    expiry_time = timezone.now() + timedelta(minutes=15)

    #Save hashed temp password
    user.current_password = make_password(current_password)
    user.current_password_expiry = expiry_time
    user.save()

    #Send email
    send_mail(
        subject="Temporary Password",
        message=f"Your temporary password is: {current_password}\nValid time is 15 minutes.",
        from_email='python.incubation4@gmail.com',
        recipient_list=[email],
        fail_silently=False,
    )

    return success_response({
        "message": "Temporary password sent to your email"
    })

# RESET PASSWORD API
@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def reset_password(request):
    email = request.data.get('email')
    current_password = request.data.get('current_password')
    new_password = request.data.get('new_password')
    confirm_password = request.data.get('confirm_password')

    #Required fields
    if not all([email, current_password, new_password, confirm_password]):
        return error_response("All fields are required", 400)

    #Password match
    if new_password != confirm_password:
        return error_response("Passwords do not match", 400)

    #Password rules
    if len(new_password) < 8:
        return error_response("Minimum 8 characters required", 400)

    if not re.search(r'\d', new_password):
        return error_response("Must contain at least 1 number", 400)

    if not re.search(r'[!@#$%^&*(),.?\":{}|<>]', new_password):
        return error_response("Must contain 1 special character", 400)

    #Check user
    try:
        user = User.objects.get(email=email, is_deleted=False)
    except User.DoesNotExist:
        return error_response("User not found", 404)

    #Check temp password exists
    if not user.current_password:
        return error_response("No temporary password generated", 400)

    #Check expiry
    if not user.current_password_expiry or timezone.now() > user.current_password_expiry:
        return error_response("Temporary password expired", 400)

    #Validate temp password
    if not check_password(current_password, user.current_password):
        return error_response("Invalid temporary password", 400)

    #Save new password (hashed)
    user.password = make_password(new_password)

    #Clear temp password
    user.current_password = None
    user.current_password_expiry = None
    user.save()

    return success_response({
        "message": "Password reset successful"
    })



@api_view(['GET'])
@authentication_classes([MyAppJWTAuthentication])
@permission_classes([IsAuthenticated])
def my_organization_keycard_summary(request, org_id):

    user = request.user
    # security check
    if not user.organization_id:
        return Response({"message": "User has no organization"}, status=400)

    if org_id != user.organization_id:
        return Response({"message": "Access denied"}, status=403)

    products = Product.objects.filter(
        organization_id=org_id,
        is_deleted=False
    )

    total_stock = products.aggregate(total=Sum('stock_quantity'))['total'] or 0
    expired_products = products.filter(expiry_date__lt=now()).count()
    low_stock = products.filter(stock_quantity__lt=10).count()

    category_count = ProductCategory.objects.filter(
        product__organization_id=org_id,
        is_deleted=False
    ).distinct().count()

    return Response({
        "Total_Stock": total_stock,
        "Expired_product": expired_products,
        "low_Stock": low_stock,
        "category": category_count
    })    



# customer_list
@api_view(['GET', 'POST'])
def customer_list(request, org_id):
    
    if request.method == 'GET':
        customers = Customer.objects.filter(organization_id=org_id)
        serializer = CustomerSerializer(customers, many=True)
        return Response(serializer.data)

    elif request.method == 'POST':
        data = request.data.copy()
        data['organization'] = org_id   # attach org_id

        serializer = CustomerSerializer(data=data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors)


# StoreProfile

@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def organization_store_profile(request, org_id):

    try:
        organization = Organization.objects.get(id=org_id)
    except Organization.DoesNotExist:
        return Response({"error": "Organization not found"}, status=404)

    # ✅ GET
    if request.method == 'GET':
        store = StoreProfile.objects.filter(organization=organization).last()

        if not store:
            return Response({"message": "No store found"}, status=404)

        serializer = StoreProfileSerializer(store)
        return Response(serializer.data)

    # ✅ POST (create or update)
    if request.method == 'POST':
        store = StoreProfile.objects.filter(organization=organization).last()

        if store:
            serializer = StoreProfileSerializer(store, data=request.data, partial=True)
        else:
            data = request.data.copy()
            data['organization'] = org_id
            serializer = StoreProfileSerializer(data=data)

        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)

        return Response(serializer.errors)
    
    #   Bill

@api_view(['GET', 'POST'])
@permission_classes([AllowAny])
def organization_bills(request, org_id):

    try:
        organization = Organization.objects.get(id=org_id)
    except Organization.DoesNotExist:
        return Response({"error": "Organization not found"}, status=404)

    # ✅ GET
    if request.method == 'GET':
        bills = Bill.objects.filter(organization=organization)
        serializer = BillSerializer(bills, many=True)
        return Response(serializer.data)

    # ✅ POST
    if request.method == 'POST':
        serializer = BillSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save(organization=organization)
            return Response(serializer.data, status=201)
        return Response(serializer.errors, status=400)

#GET Bill and Bill items
@api_view(['GET'])
@authentication_classes([JWTAuthentication])
@permission_classes([IsAuthenticated])
def get_transactions(request, org_id):
    current_user = request.user

    if not current_user.organization_id:
        return Response({
            "success": False,
            "message": "User has no organization"
        }, status=400)

    if org_id != current_user.organization_id:
        return Response({
            "success": False,
            "message": "Access denied"
        }, status=403)

    bills = Bill.objects.filter(organization_id=org_id).prefetch_related('items')

    # Filter parameters
    date_param = request.GET.get('date')
    month_param = request.GET.get('month')
    year_param = request.GET.get('year')

    if date_param:
        # Priority 1: Specific Date (YYYY-MM-DD)
        bills = bills.filter(created_at__date=date_param)
    elif month_param:
        # Priority 2: Specific Month (YYYY-MM or MM)
        if '-' in month_param:
            y, m = month_param.split('-')
            bills = bills.filter(created_at__year=int(y), created_at__month=int(m))
        else:
            bills = bills.filter(created_at__month=int(month_param))
            if year_param:
                bills = bills.filter(created_at__year=int(year_param))
            else:
                bills = bills.filter(created_at__year=timezone.now().year)
    elif year_param:
        # Priority 3: Specific Year (YYYY)
        bills = bills.filter(created_at__year=int(year_param))
    else:
        # Default: Current Month
        current_date = timezone.now()
        bills = bills.filter(created_at__year=current_date.year, created_at__month=current_date.month)

    bills = bills.order_by('-created_at')

    data = []
    for bill in bills:
        items_data = []
        for item in bill.items.all():
            items_data.append({
                "item_id": item.id,
                "product_name": item.product_name,
                "quantity": item.quantity,
                "price": str(item.price),
                "gst_amount": float(item.gst_amount),
                "gst_percent": float(item.gst_percent),
                "total_price": str(item.total_price)
            })

        data.append({
            "date": bill.created_at.strftime("%Y-%m-%d %H:%M:%S"), 
            "billno": bill.id,
            "customer_name": bill.customer_name or "",
            "customer_phone": bill.customer_phone or "",
            "total_amount": str(bill.total_amount),
            "payment_mode": bill.payment_mode,
            "total_items": bill.total_items,
            "items": items_data
        })

    return Response({
        "success": True,
        "count": len(data),
        "data": data
    })


# # GET Bill and Bill items + Excel Download
# @api_view(['GET'])
# @authentication_classes([JWTAuthentication])
# @permission_classes([IsAuthenticated])
# def get_transactions(request, org_id):
#     import pandas as pd
#     from django.http import HttpResponse
#     from django.utils import timezone

#     current_user = request.user

#     if not current_user.organization_id:
#         return Response({
#             "success": False,
#             "message": "User has no organization"
#         }, status=400)

#     if org_id != current_user.organization_id:
#         return Response({
#             "success": False,
#             "message": "Access denied"
#         }, status=403)

#     bills = Bill.objects.filter(
#         organization_id=org_id
#     ).prefetch_related('items')

#     # Filter parameters
#     date_param = request.GET.get('date')
#     month_param = request.GET.get('month')
#     year_param = request.GET.get('year')

#     if date_param:
#         bills = bills.filter(created_at__date=date_param)

#     elif month_param:
#         if '-' in month_param:
#             y, m = month_param.split('-')
#             bills = bills.filter(
#                 created_at__year=int(y),
#                 created_at__month=int(m)
#             )
#         else:
#             bills = bills.filter(created_at__month=int(month_param))

#             if year_param:
#                 bills = bills.filter(created_at__year=int(year_param))
#             else:
#                 bills = bills.filter(
#                     created_at__year=timezone.now().year
#                 )

#     elif year_param:
#         bills = bills.filter(created_at__year=int(year_param))

#     else:
#         current_date = timezone.now()
#         bills = bills.filter(
#             created_at__year=current_date.year,
#             created_at__month=current_date.month
#         )

#     bills = bills.order_by('-created_at')

#     # Excel Download
#     if download == "excel":

#       excel_data = []

#     for bill in bills:
#         for item in bill.items.all():

#             excel_data.append({
#                 "Date": bill.created_at.strftime("%Y-%m-%d %H:%M:%S"),
#                 "Bill No": bill.id,
#                 "Customer Name": bill.customer_name or "",
#                 "Customer Phone": bill.customer_phone or "",
#                 "Payment Mode": bill.payment_mode,
#                 "Product Name": item.product_name,
#                 "Quantity": item.quantity,
#                 "Price": float(item.price),
#                 "GST %": float(item.gst_percent),
#                 "GST Amount": float(item.gst_amount),
#                 "Total Price": float(item.total_price),
#                 "Bill Total": float(bill.total_amount),
#             })

#     if not excel_data:
#         return Response({
#             "success": False,
#             "message": "No transaction data found"
#         }, status=404)

#     df = pd.DataFrame(excel_data)

#     response = HttpResponse(
#         content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
#     )

#     response['Content-Disposition'] = (
#         'attachment; filename=transactions.xlsx'
#     )

#     df.to_excel(response, index=False)

#     return response
  
#soldout

@api_view(['GET'])
@permission_classes([AllowAny]) 
def category_split_summary(request, org_id):
    today = now().date()

    # ✅ Get today's items
    items = BillItem.objects.filter(
        bill__organization_id=org_id,
        bill__created_at__date=today
    )

    # ✅ Group by category
    category_data = items.values('category').annotate(
        total_quantity=Sum('quantity'),
        total_weight=Sum('weight')
    )

    result = []

    for data in category_data:
        category_name = data['category']

        # ✅ Fruits & Vegetables → KG
        if category_name in ["Fruits", "Vegetables"]:
            total_sold = data['total_weight'] or 0
            unit = "kg"
        else:
            total_sold = data['total_quantity'] or 0
            unit = "qty"

        result.append({
            "category": category_name,
            "total_sold": total_sold,
            "unit": unit
        })

    return Response({
        "date": today,
        "organization_id": org_id,
        "categories": result
    })

@api_view(["GET"])
@authentication_classes([JWTAuthentication])
@permission_classes([IsAuthenticated])
def bill_print_view(request, org_id, bill_no):
    try:
        bill = Bill.objects.get(
            organization_id=org_id,
            id=bill_no
        )
    except Bill.DoesNotExist:
        return HttpResponse("Bill not found", status=404)

    bill_items = BillItem.objects.filter(bill=bill)
    org = bill.organization
    
    # Try to get store profile for more specific details
    store = StoreProfile.objects.filter(organization=org).first()
    
    # Try to find a phone number for the organization/store
    org_phone = ""
    if org:
        # Check if any user (admin first) has a phone number
        admin_user = User.objects.filter(organization=org, role_id=1).first()
        if admin_user and admin_user.phone:
            org_phone = admin_user.phone
        else:
            any_user = User.objects.filter(organization=org).exclude(phone=None).exclude(phone="").first()
            if any_user:
                org_phone = any_user.phone

    data = {
        "organization_name": store.store_name if store else (org.organizationName if org else ""),
        "organization_gst": store.gst_number if store else (org.gst_number if org else ""),
        "organization_address": store.store_address if store else (org.Address if org else ""),
        "organization_phone": org_phone,

        "customer_name": bill.customer_name or "Walk-in Customer",
        "customer_phone": bill.customer_phone or "",
        "id": bill.id,
        "cashier": request.user.name if request.user.is_authenticated else "Guest",
        "date": bill.created_at.strftime("%d/%m/%Y"),
        "time": bill.created_at.strftime("%I:%M %p"),
        "payment_mode": bill.payment_mode or "",
        "total_qty": sum(item.quantity for item in bill_items),
        "total_items": bill.total_items,
        "total_price": bill.total_amount,


        "items": [
            {
                "product_name": item.product_name,
                "quantity": item.quantity,
                "price": item.price,
                "gst": item.gst_percent,
                "gst_amount": item.gst_amount,
                "total_price": item.total_price,
            }
            for item in bill_items
        ]
    }
    if request.GET.get("print") in ["true", "True", "1"]:
        if pisa is None:
            return HttpResponse("PDF generation dependency is not installed", status=503)

        html = render_to_string("bill.html", {
            "bill": data,
            "is_pdf": True
        })

        response = HttpResponse(content_type="application/pdf")
        response["Content-Disposition"] = f'inline; filename="bill_{data.get("id")}.pdf"'

        pisa_status = pisa.CreatePDF(
            html,
            dest=response,
            encoding="utf-8"
        )

        if pisa_status.err:
            return HttpResponse("Error generating PDF", status=500)

        return response

    return render(request, "bill.html", {
        "bill": data,
        "is_pdf": False
    })


# Revenue API - Weekly Sales Revenue for Bar Chart
@api_view(['GET'])
@authentication_classes([JWTAuthentication])
@permission_classes([IsAuthenticated])
def revenue(request, org_id):
    """
    Get weekly revenue data for bar chart visualization.
    
    Query Parameters:
    - date (optional): YYYY-MM-DD format to get revenue for that week
    
    Returns weekly revenue amounts grouped by date within the selected week.
    """
    from datetime import datetime, timedelta
    from django.db.models import Sum
    from django.db.models.functions import TruncDate
    
    try:
        current_user = request.user

        # ❌ Verify user is authenticated
        if not current_user or not current_user.is_authenticated:
            return Response({
                "success": False,
                "message": "Authentication required. Please login first.",
                "code": "AUTH_REQUIRED"
            }, status=status.HTTP_401_UNAUTHORIZED)

        # ❌ Verify user has organization
        if not current_user.organization_id:
            return Response({
                "success": False,
                "message": "User is not assigned to any organization. Contact administrator.",
                "code": "NO_ORGANIZATION"
            }, status=status.HTTP_400_BAD_REQUEST)

        # ❌ Verify organization ID format
        if not org_id or not isinstance(org_id, str) or len(org_id.strip()) == 0:
            return Response({
                "success": False,
                "message": "Invalid organization ID provided.",
                "code": "INVALID_ORG_ID"
            }, status=status.HTTP_400_BAD_REQUEST)

        # ❌ Verify access to organization (authorization)
        if org_id.strip() != str(current_user.organization_id).strip():
            return Response({
                "success": False,
                "message": "Access denied. You don't have permission to view this organization's revenue data.",
                "code": "ACCESS_DENIED"
            }, status=status.HTTP_403_FORBIDDEN)

        # ❌ Verify organization exists
        try:
            organization = Organization.objects.get(id=org_id)
            if organization.is_deleted:
                return Response({
                    "success": False,
                    "message": "Organization has been deleted.",
                    "code": "ORG_DELETED"
                }, status=status.HTTP_404_NOT_FOUND)
        except Organization.DoesNotExist:
            return Response({
                "success": False,
                "message": "Organization not found. Please verify the organization ID.",
                "code": "ORG_NOT_FOUND"
            }, status=status.HTTP_404_NOT_FOUND)

        # ❌ Get and validate date parameter
        date_param = request.GET.get('date', '').strip()
        
        if date_param:
            try:
                target_date = datetime.strptime(date_param, '%Y-%m-%d').date()
                # Validate date is not in future
                if target_date > timezone.now().date():
                    return Response({
                        "success": False,
                        "message": "Cannot retrieve revenue data for future dates.",
                        "code": "FUTURE_DATE"
                    }, status=status.HTTP_400_BAD_REQUEST)
            except ValueError as e:
                return Response({
                    "success": False,
                    "message": "Invalid date format. Please use YYYY-MM-DD format (e.g., 2026-04-29).",
                    "code": "INVALID_DATE_FORMAT"
                }, status=status.HTTP_400_BAD_REQUEST)
        else:
            # Use current date if no date provided
            target_date = timezone.now().date()

        # ✅ Calculate week start (Monday) and week end (Sunday)
        weekday = target_date.weekday()  # 0=Monday, 6=Sunday
        week_start = target_date - timedelta(days=weekday)
        week_end = week_start + timedelta(days=6)

        # ✅ Get bills for the week, grouped by date
        try:
            bills = Bill.objects.filter(
                organization_id=org_id,
                created_at__date__gte=week_start,
                created_at__date__lte=week_end
            ).annotate(
                bill_date=TruncDate('created_at')
            ).values('bill_date').annotate(
                daily_revenue=Sum('total_amount')
            ).order_by('bill_date')
        except Exception as e:
            return Response({
                "success": False,
                "message": "Error retrieving revenue data from database. Please try again later.",
                "code": "DB_ERROR",
                "details": str(e) if request.GET.get('debug') == 'true' else None
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        # ✅ Format response data for bar chart
        revenue_data = []
        
        # If no bills, return empty data for the week
        if not bills.exists() if hasattr(bills, 'exists') else len(bills) == 0:
            # Return week structure with 0 values for all days
            for i in range(7):
                day = week_start + timedelta(days=i)
                revenue_data.append({
                    "date": day.strftime('%Y-%m-%d'),
                    "day_name": ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'][i],
                    "revenue": 0.0
                })
        else:
            # Create a dict of dates with revenue for quick lookup
            revenue_dict = {}
            for bill in bills:
                bill_date_str = str(bill['bill_date'])
                revenue_dict[bill_date_str] = float(bill['daily_revenue']) if bill['daily_revenue'] else 0.0
            
            # Add all 7 days of the week
            for i in range(7):
                day = week_start + timedelta(days=i)
                day_str = day.strftime('%Y-%m-%d')
                revenue_data.append({
                    "date": day_str,
                    "day_name": ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'][i],
                    "revenue": revenue_dict.get(day_str, 0.0)
                })

        # ✅ Calculate total weekly revenue
        total_weekly_revenue = sum(item['revenue'] for item in revenue_data)

        return Response({
            "success": True,
            "message": "Revenue data retrieved successfully.",
            "week_start": week_start.strftime('%Y-%m-%d'),
            "week_end": week_end.strftime('%Y-%m-%d'),
            "total_revenue": round(total_weekly_revenue, 2),
            "revenue_data": revenue_data,
            "organization_id": org_id,
            "generated_at": timezone.now().isoformat()
        }, status=status.HTTP_200_OK)

    except Exception as e:
        # Catch any unexpected errors
        import traceback
        error_trace = traceback.format_exc()
        return Response({
            "success": False,
            "message": "An unexpected error occurred. Please contact support.",
            "code": "UNEXPECTED_ERROR",
            "details": error_trace if request.GET.get('debug') == 'true' else None
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
