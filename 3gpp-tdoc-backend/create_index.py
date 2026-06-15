from qdrant_client import QdrantClient
from qdrant_client.http.models import PayloadSchemaType
import os
from dotenv import load_dotenv

# 加载环境变量
load_dotenv()

# 从环境变量读取配置
QDRANT_URL = os.getenv("QDRANT_URL")
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY")
COLLECTION_NAME = os.getenv("QDRANT_COLLECTION", "knowledge_chunks")  # 根据实际使用修改

print(f"连接 Qdrant 云服务: {QDRANT_URL}")
print(f"目标集合: {COLLECTION_NAME}")

# 连接云端 Qdrant
client = QdrantClient(
    url=QDRANT_URL,
    api_key=QDRANT_API_KEY
)

# 需要创建索引的字段列表（根据错误提示添加）
fields_to_index = [
    ("agenda_item", PayloadSchemaType.KEYWORD),  # 当前报错的字段
    ("source_type", PayloadSchemaType.KEYWORD),  # 之前报错的字段
    ("doc_id", PayloadSchemaType.KEYWORD),
    ("tdoc_id", PayloadSchemaType.KEYWORD),
    ("user_id", PayloadSchemaType.KEYWORD),
]

print(f"\n为集合 '{COLLECTION_NAME}' 创建索引...")

for field_name, field_type in fields_to_index:
    try:
        client.create_payload_index(
            collection_name=COLLECTION_NAME,
            field_name=field_name,
            field_schema=field_type
        )
        print(f"✅ 索引 '{field_name}' 创建成功")
    except Exception as e:
        error_msg = str(e)
        if "already exists" in error_msg:
            print(f"⚠️ 索引 '{field_name}' 已存在，跳过")
        else:
            print(f"❌ 索引 '{field_name}' 创建失败: {error_msg[:100]}")

# 查看已创建的索引
print(f"\n集合 '{COLLECTION_NAME}' 的当前索引:")
try:
    collection_info = client.get_collection(COLLECTION_NAME)
    if hasattr(collection_info, 'payload_schema') and collection_info.payload_schema:
        for field, schema in collection_info.payload_schema.items():
            print(f"  - {field}: {schema.data_type}")
    else:
        print("  没有找到任何索引")
except Exception as e:
    print(f"获取索引信息失败: {e}")

client.close()
print("\n完成！")