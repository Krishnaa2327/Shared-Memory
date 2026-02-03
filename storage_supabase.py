from supabase import create_client
from datetime import datetime
import os
import uuid

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_ANON_KEY")

supabase = create_client(SUPABASE_URL, SUPABASE_KEY)


def add_memory(memory):
    data = {
        "id": f"mem_{uuid.uuid4().hex[:16]}",
        "project": memory.project,
        "content": memory.content,
        "tags": memory.tags,
        "created_at": datetime.utcnow().isoformat(),
        "updated_at": datetime.utcnow().isoformat()
    }

    supabase.table("memories").insert(data).execute()
    return data


def list_memories(project=None, limit=50):
    query = supabase.table("memories").select("*").limit(limit)

    if project:
        query = query.eq("project", project)

    result = query.execute()
    return result.data


def search_memories(query_text, limit=10):
    result = (
        supabase
        .table("memories")
        .select("*")
        .or_(
            f"content.ilike.%{query_text}%,"
            f"project.ilike.%{query_text}%"
        )
        .limit(limit)
        .execute()
    )
    return result.data


def update_memory(memory_id, content=None, tags=None):
    update_data = {"updated_at": datetime.utcnow().isoformat()}

    if content is not None:
        update_data["content"] = content
    if tags is not None:
        update_data["tags"] = tags

    supabase.table("memories").update(update_data).eq("id", memory_id).execute()


def delete_memory(memory_id):
    supabase.table("memories").delete().eq("id", memory_id).execute()
