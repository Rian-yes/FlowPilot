import logging
from typing import List, Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from app.config import settings
from app.forms.pdf_extractor import PDFProfileExtractor
from app.forms.schemas import ProfileConflict, ProfileCreate, ProfileResponse, ProfileUpdate, ProfileUploadResponse
from app.state.database import get_db
from app.state.models import UserProfile

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/profiles", tags=["Profiles"])

DEFAULT_SEED_PROFILE = {
    "name": "Standard FlowPilot Persona",
    "is_default": True,
    "data": {
        "first_name": "Alex",
        "middle_name": "James",
        "last_name": "Mercer",
        "preferred_name": "Alex",
        "full_name": "Alex James Mercer",
        "gender": "Male",
        "date_of_birth": "1994-08-14",
        "nationality": "United States",
        "email": "alex.mercer@flowpilot.dev",
        "secondary_email": "alex.mercer.personal@gmail.com",
        "phone": "+1 (555) 234-5678",
        "address": "742 Evergreen Terrace",
        "address2": "Suite 1400, Floor 4",
        "city": "Springfield",
        "state": "Oregon",
        "zip_code": "97477",
        "country": "United States",
        "company": "FlowPilot Technologies",
        "job_title": "Senior Automation Engineer",
        "target_role": "Lead Distributed Systems & Automation Engineer",
        "industry": "Software & Cloud Infrastructure",
        "experience_years": "8+",
        "employment_type": "Full-time",
        "notice_period": "Immediate / 2 Weeks",
        "current_salary": "$195,000 USD",
        "expected_salary": "$225,000 USD",
        "work_authorization": "Yes",
        "degree": "Master of Science in Computer Science",
        "field_of_study": "Distributed Systems & Machine Learning",
        "university": "University of California, Berkeley",
        "graduation_year": "2018",
        "gpa": "3.92 / 4.0",
        "primary_skills": "Python, Go, TypeScript, Rust, C++",
        "frameworks": "FastAPI, React, Playwright, Scrapling, Next.js, PyTorch",
        "databases": "PostgreSQL, Redis, ClickHouse, SQLite, MongoDB",
        "cloud_platforms": "AWS, Kubernetes, Docker, Terraform, GitHub Actions",
        "certifications": "AWS Certified Solutions Architect Professional, CKA",
        "website": "https://flowpilot.dev",
        "linkedin": "https://linkedin.com/in/alex-mercer-automation",
        "github": "https://github.com/flowpilot-demo",
        "twitter": "https://x.com/flowpilot_dev",
        "summary": "Full-stack engineer specializing in autonomous web state observers and robust headless automation.",
        "cover_letter": "I am passionate about autonomous systems that bridge web data extraction with robust operational state tracking.",
        "key_achievement": "Architected an autonomous web state verification cluster processing 15M+ DOM updates daily with 99.98% uptime.",
    },
}

@router.get("/", response_model=List[ProfileResponse])
async def list_profiles(db: AsyncSession = Depends(get_db)):
    """Lists all stored persona profiles, seeding a default one if none exist."""
    stmt = select(UserProfile).order_by(UserProfile.is_default.desc(), UserProfile.id.asc())
    result = await db.execute(stmt)
    profiles = result.scalars().all()

    if not profiles:
        # Seed default profile
        seed = UserProfile(
            name=DEFAULT_SEED_PROFILE["name"],
            is_default=True,
            data=DEFAULT_SEED_PROFILE["data"],
        )
        db.add(seed)
        await db.commit()
        await db.refresh(seed)
        return [seed]

    if not any(p.is_default for p in profiles):
        profiles[0].is_default = True
        await db.commit()
        await db.refresh(profiles[0])

    return profiles

@router.post("/", response_model=ProfileResponse, status_code=status.HTTP_201_CREATED)
async def create_profile(payload: ProfileCreate, db: AsyncSession = Depends(get_db)):
    """Creates a new persona profile."""
    # Check if name already exists
    stmt = select(UserProfile).where(UserProfile.name == payload.name)
    existing = (await db.execute(stmt)).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=400, detail=f"Profile with name '{payload.name}' already exists.")

    if payload.is_default:
        # Unset previous default
        all_stmt = select(UserProfile).where(UserProfile.is_default == True)
        curr_defaults = (await db.execute(all_stmt)).scalars().all()
        for p in curr_defaults:
            p.is_default = False

    profile = UserProfile(
        name=payload.name,
        is_default=payload.is_default,
        data=payload.data,
    )
    db.add(profile)
    await db.commit()
    await db.refresh(profile)
    return profile

@router.post("/upload-pdf", response_model=ProfileUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_profile_pdf(
    file: UploadFile = File(...),
    profile_name: Optional[str] = Form(None),
    is_default: bool = Form(False),
    target_profile_id: Optional[str] = Form(None),
    db: AsyncSession = Depends(get_db),
):
    """Accepts a PDF resume/marksheet/document, extracts all fields, and either creates a new
    UserProfile or merges into target_profile_id while flagging conflicting values for user choice."""
    filename = file.filename or "resume.pdf"
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file must be a valid PDF document (.pdf)."
        )

    try:
        content = await file.read()
        if not content:
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")
        extracted = PDFProfileExtractor.extract_from_bytes(content)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to extract profile from PDF: {e}", exc_info=True)
        raise HTTPException(status_code=400, detail=f"Failed to process PDF file: {str(e)}")

    raw_snippet = extracted.pop("_raw_text_snippet", "")

    # Merge into an existing persona if target_profile_id is supplied
    parsed_target_id: Optional[int] = None
    if target_profile_id is not None and str(target_profile_id).strip().isdigit():
        parsed_target_id = int(str(target_profile_id).strip())

    if parsed_target_id is not None:
        existing_profile = await db.get(UserProfile, parsed_target_id)
        if not existing_profile:
            raise HTTPException(status_code=404, detail="Target profile not found.")

        merged_data = dict(existing_profile.data or {})
        added_fields: List[str] = []
        conflicts: List[ProfileConflict] = []
        placeholders = {"personal profile", "user", ""}
        alias_groups = {
            "dob": "date_of_birth",
            "birth_date": "date_of_birth",
            "birthdate": "date_of_birth",
            "date_of_birth": "date_of_birth",
            "phone_number": "phone",
            "mobile": "phone",
            "mobile_number": "phone",
            "emails": "email",
            "email_id": "email",
            "current_address": "address",
            "gpa": "cgpa",
        }
        # Map canonical alias -> existing key present in merged_data
        existing_canon_map = {alias_groups.get(k.lower(), k.lower()): k for k in merged_data.keys()}

        for k, new_val in extracted.items():
            if new_val is None:
                continue
            new_str = str(new_val).strip()
            if not new_str or new_str.lower() in placeholders:
                continue

            canon = alias_groups.get(k.lower(), k.lower())
            target_key = existing_canon_map.get(canon, k)
            old_val = merged_data.get(target_key)
            old_str = str(old_val).strip() if old_val is not None else ""

            if not old_str or old_str.lower() in placeholders:
                merged_data[target_key] = new_val
                existing_canon_map[canon] = target_key
                added_fields.append(target_key)
            elif old_str.lower() != new_str.lower():
                conflicts.append(ProfileConflict(key=target_key, existing_value=old_val, new_value=new_val))

        existing_profile.data = merged_data
        flag_modified(existing_profile, "data")
        await db.commit()
        await db.refresh(existing_profile)

        resumes_dir = settings.STORAGE_DIR / "resumes"
        resumes_dir.mkdir(parents=True, exist_ok=True)
        resume_file = resumes_dir / f"profile_{existing_profile.id}.pdf"
        if not resume_file.exists():
            resume_file.write_bytes(content)

        msg = f"Merged '{filename}' into '{existing_profile.name}': {len(added_fields)} added, {len(conflicts)} conflict(s)."
        return ProfileUploadResponse(
            profile=ProfileResponse.model_validate(existing_profile),
            extracted_data=extracted,
            raw_snippet=raw_snippet,
            message=msg,
            added_fields=added_fields,
            conflicts=conflicts,
        )

    # Resolve profile name
    name = profile_name.strip() if profile_name and profile_name.strip() else None
    if not name:
        cand_name = extracted.get("full_name")
        if cand_name and cand_name != "Personal Profile":
            name = f"{cand_name} (Resume)"
        else:
            base_fname = filename.rsplit(".", 1)[0]
            name = f"Resume - {base_fname}"

    # Ensure uniqueness
    stmt = select(UserProfile).where(UserProfile.name == name)
    existing = (await db.execute(stmt)).scalar_one_or_none()
    if existing:
        import time
        name = f"{name} ({int(time.time()) % 10000})"

    if is_default:
        all_stmt = select(UserProfile).where(UserProfile.is_default == True)
        curr_defaults = (await db.execute(all_stmt)).scalars().all()
        for p in curr_defaults:
            p.is_default = False

    profile = UserProfile(
        name=name,
        is_default=is_default,
        data=extracted,
    )
    db.add(profile)
    await db.commit()
    await db.refresh(profile)

    # Persist original PDF for <input type="file"> auto-attach during autofill
    resumes_dir = settings.STORAGE_DIR / "resumes"
    resumes_dir.mkdir(parents=True, exist_ok=True)
    (resumes_dir / f"profile_{profile.id}.pdf").write_bytes(content)

    return ProfileUploadResponse(
        profile=ProfileResponse.model_validate(profile),
        extracted_data=extracted,
        raw_snippet=raw_snippet,
        message=f"Profile '{name}' successfully extracted and saved."
    )

@router.get("/{profile_id}/resume.pdf")
async def get_profile_resume_pdf(profile_id: int):
    """Serves the stored PDF resume for a persona so extensions/autofillers can attach it to file inputs."""
    pdf_path = settings.STORAGE_DIR / "resumes" / f"profile_{profile_id}.pdf"
    if not pdf_path.is_file():
        raise HTTPException(status_code=404, detail="No stored PDF resume for this profile.")
    return FileResponse(pdf_path, media_type="application/pdf", filename="resume.pdf")

@router.get("/{profile_id}", response_model=ProfileResponse)
async def get_profile(profile_id: int, db: AsyncSession = Depends(get_db)):
    """Retrieves a specific persona profile by ID."""
    profile = await db.get(UserProfile, profile_id)
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found.")
    return profile

@router.put("/{profile_id}", response_model=ProfileResponse)
async def update_profile(profile_id: int, payload: ProfileUpdate, db: AsyncSession = Depends(get_db)):
    """Updates an existing profile."""
    profile = await db.get(UserProfile, profile_id)
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found.")

    if payload.name is not None:
        profile.name = payload.name
    if payload.is_default is not None:
        if payload.is_default:
            all_stmt = select(UserProfile).where(UserProfile.is_default == True)
            curr_defaults = (await db.execute(all_stmt)).scalars().all()
            for p in curr_defaults:
                p.is_default = False
        profile.is_default = payload.is_default
    if payload.data is not None:
        profile.data = dict(payload.data)
        flag_modified(profile, "data")

    await db.commit()
    await db.refresh(profile)
    return profile

@router.delete("/{profile_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_profile(profile_id: int, db: AsyncSession = Depends(get_db)):
    """Deletes a persona profile."""
    profile = await db.get(UserProfile, profile_id)
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found.")
    was_default = bool(profile.is_default)
    await db.delete(profile)
    await db.commit()
    if was_default:
        first_rem = (await db.execute(select(UserProfile).order_by(UserProfile.id.asc()).limit(1))).scalars().first()
        if first_rem:
            first_rem.is_default = True
            await db.commit()
    return None
