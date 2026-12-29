"""
Maintain all the database models used in authentication.

List of models corresponding to mysql tables: ['User' => 'user']
"""

import string
from datetime import datetime, timezone
from typing import Any, Dict, Tuple, Type

from passlib.apps import custom_app_context as pwd_context
from sqlalchemy import Column, DateTime, Integer, String, Text

import database
from database import Base, DeclEnum


class Role(DeclEnum):
    """Roles available for users."""

    admin = "admin", "Admin"
    user = "user", "User"
    contributor = "contributor", "Contributor"
    tester = "tester", "Tester"


class User(Base):
    """Model for an user."""

    __tablename__ = 'user'
    __table_args__ = {'mysql_engine': 'InnoDB'}
    id = Column(Integer, primary_key=True)
    name = Column(String(50), unique=True)
    email = Column(String(255), unique=True, nullable=True)
    github_token = Column(Text(), nullable=True)
    # GitHub username; populated at OAuth login and used by the API to
    # authorize fork-run triggers.
    github_login = Column(String(255), nullable=True)
    password = Column(String(255), unique=False, nullable=False)
    role = Column(Role.db_type())
    # Set when the account is deactivated. Browser sessions for a user with
    # this set are ended in before_app_request.
    deactivated_at = Column(DateTime(timezone=True), nullable=True)

    def __init__(self, name, role=Role.user, email=None, password='', github_token=None, github_login=None) -> None:
        """
        Parametrized constructor for the User model.

        :param name: The value of the 'name' field of User model
        :type name: str
        :param role: The value of the 'role' field of User model
        :type role: Role
        :param email: The value of the 'email' field of User model (None by
        default)
        :type email: str
        :param password: The value of the 'password' field of User model (
        empty by default)
        :type password: str
        """
        self.name = name
        self.email = email
        self.password = password
        self.role = role
        self.github_token = github_token
        self.github_login = github_login

    def __repr__(self) -> str:
        """
        Represent a User Model by its 'name' Field.

        :return str(name): Returns the string containing 'name' field
         of the User model
        :rtype str(name): str
        """
        return f'<User {self.name}>'
    
    @property
    def is_deactivated(self) -> bool:
        """Return True if this account has been deactivated."""
        return self.deactivated_at is not None

    def mark_deactivated(self) -> None:
        """Record that this account was deactivated, now."""
        self.deactivated_at = datetime.now(timezone.utc)

    @staticmethod
    def generate_hash(password: str) -> str:
        """
        Generate a Hash value for a password.

        :param password: The password to be hashed
        :type password: str
        :return : The hashed password
        :rtype : str
        """
        # Go for increased strength no matter what
        return pwd_context.hash(password, category='admin')

    @staticmethod
    def create_random_password(length=16) -> str:
        """
        Create a random password of default length 16.

        :param length: If parameter is passed, length will be the parameter.
        16 by default
        :type length: int
        :return : Randomly generated password
        :rtype : str
        """
        chars = string.ascii_letters + string.digits + '!@#$%^&*()'
        import os
        return ''.join(chars[ord(os.urandom(1)) % len(chars)] for i in range(length))

    def is_password_valid(self, password) -> Any:
        """
        Check the validity of the password.

        :param password: The password to be validated
        :type password: str
        :return : Validity of password
        :rtype : boolean
        """
        return pwd_context.verify(password, self.password)

    def update_password(self, new_password) -> None:
        """
        Update the password to a new one.

        :param new_password: The new password to be updated
        :type new_password: str
        """
        self.password = self.generate_hash(new_password)

    @property
    def is_admin(self):
        """
        Verify if an User is a admin.

        :return : Checks if User has an admin role
        :rtype: boolean
        """
        return self.role == Role.admin

    def has_role(self, name) -> Any:
        """
        Check whether the User has a particular role.

        :param name: Role of the user
        :type name: str
        :return : Checks whether a User has 'name' role
        :rtype: boolean
        """
        return self.role.value == name or self.is_admin
