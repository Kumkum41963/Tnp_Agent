from datetime import datetime
from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database.db import Base


class Company(Base):
    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str | None] = mapped_column(String(255))
    raw_email: Mapped[str | None] = mapped_column(Text)
    custom_instructions: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(64), default="draft", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    requirements: Mapped[list["Requirement"]] = relationship(
        back_populates="company", cascade="all, delete-orphan"
    )
    form_versions: Mapped[list["FormVersion"]] = relationship(
        back_populates="company", cascade="all, delete-orphan"
    )
    message_versions: Mapped[list["MessageVersion"]] = relationship(
        back_populates="company", cascade="all, delete-orphan"
    )
    distribution_logs: Mapped[list["DistributionLog"]] = relationship(
        back_populates="company", cascade="all, delete-orphan"
    )


class Requirement(Base):
    __tablename__ = "requirements"

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    extracted_data: Mapped[dict] = mapped_column(JSONB, nullable=False)
    conflicts: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    source_references: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    company: Mapped["Company"] = relationship(back_populates="requirements")

    __table_args__ = (UniqueConstraint("company_id", "version", name="uq_req_company_version"),)


class FormVersion(Base):
    __tablename__ = "form_versions"

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    form_version: Mapped[int] = mapped_column(Integer, nullable=False)
    questions_json: Mapped[dict] = mapped_column(JSONB, nullable=False)
    is_approved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    google_form_id: Mapped[str | None] = mapped_column(String(255))
    google_form_url: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    company: Mapped["Company"] = relationship(back_populates="form_versions")
    message_versions: Mapped[list["MessageVersion"]] = relationship(back_populates="based_on_form_version")

    __table_args__ = (UniqueConstraint("company_id", "form_version", name="uq_form_company_version"),)


class MessageVersion(Base):
    __tablename__ = "message_versions"

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    based_on_form_version_id: Mapped[int] = mapped_column(
        ForeignKey("form_versions.id", ondelete="RESTRICT"), nullable=False
    )
    message_version: Mapped[int] = mapped_column(Integer, nullable=False)
    message_content: Mapped[str] = mapped_column(Text, nullable=False)
    is_approved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_outdated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    company: Mapped["Company"] = relationship(back_populates="message_versions")
    based_on_form_version: Mapped["FormVersion"] = relationship(back_populates="message_versions")

    __table_args__ = (UniqueConstraint("company_id", "message_version", name="uq_msg_company_version"),)


class DistributionLog(Base):
    __tablename__ = "distribution_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    form_version_id: Mapped[int] = mapped_column(ForeignKey("form_versions.id"), nullable=False)
    message_version_id: Mapped[int] = mapped_column(ForeignKey("message_versions.id"), nullable=False)
    recipient_ref: Mapped[str] = mapped_column(String(255), nullable=False)
    provider_response: Mapped[dict | None] = mapped_column(JSONB)
    send_status: Mapped[str] = mapped_column(String(64), nullable=False)
    delivery_status: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    company: Mapped["Company"] = relationship(back_populates="distribution_logs")