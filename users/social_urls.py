from django.urls import path

from .views import (
    FriendAcceptView,
    FriendDeclineView,
    FriendRequestView,
    FriendshipDeleteView,
    FriendsListView,
)

urlpatterns = [
    path("friends/", FriendsListView.as_view(), name="friends-list"),
    path("friends/request/", FriendRequestView.as_view(), name="friend-request"),
    path("friends/<int:pk>/accept/", FriendAcceptView.as_view(), name="friend-accept"),
    path("friends/<int:pk>/decline/", FriendDeclineView.as_view(), name="friend-decline"),
    path("friends/<int:pk>/", FriendshipDeleteView.as_view(), name="friend-detail"),
]
