from rest_framework import authentication, exceptions
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework.authentication import BaseAuthentication

class MyAppJWTAuthentication(JWTAuthentication):
    """
    Custom JWT authentication class for MyApp.
    """
    def authenticate(self, request):
        return super().authenticate(request)

        print("Authorization Header:", request.headers.get('Authorization'))



    # def authenticate(self, request):
    #  header = request.headers.get('Authorization')

    #  if not header:
    #     return None

    #  try:
    #     token = header.split(' ')[1]
    #     payload = jwt.decode(token, SECRET_KEY, algorithms=['HS256'])
    #     user = User.objects.get(user_id=payload['user_id'])
    #     return (user, None)
    #  except:
    #     return None       
