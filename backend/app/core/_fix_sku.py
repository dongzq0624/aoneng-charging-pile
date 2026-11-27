"""
修复 SKU 里带中文描述的脏数据。
规则：AN-{类型码}-{功率}K-{形态码}
"""
import asyncio
import re
from sqlalchemy import text
from app.core.database import AsyncSessionLocal


async def main():
    async with AsyncSessionLocal() as db:
        rows = (await db.execute(text(
            "SELECT id, sku, name, category, power_kw FROM biz_product ORDER BY id"
        ))).fetchall()

        # 识别脏 SKU：含中文
        bad = []
        good_example = None
        for r in rows:
            if re.search(r"[\u4e00-\u9fff]", r[1]):
                bad.append(r)
            elif good_example is None:
                good_example = r

        print(f"📋 总记录: {len(rows)} | 脏 SKU: {len(bad)}")
        print(f"   示例好 SKU: {good_example[1]}  ← {good_example[2]}")

        # 类型码
        CAT_CODE = {"交流桩": "AEV", "直流桩": "DC", "超充桩": "SC", "便携桩": "CB"}

        updates = []
        for r in bad:
            id_, sku, name, cat, power = r
            name_s = str(name or "")
            power = float(power or 0)
            code = CAT_CODE.get(cat, "EV")

            # 形态后缀
            full = f"{name_s}"
            suffix = ""
            if "壁挂" in full: suffix = "-W"
            elif "立柱" in full: suffix = "-F"
            elif "落地" in full: suffix = "-F"
            elif "分体" in full and "主机" in full: suffix = "-MH"
            elif "分体" in full and ("终端" in full or "枪" in full): suffix = "-MT"
            elif "双枪" in full: suffix = "-D"
            elif "群充" in full: suffix = "-G"
            elif "便携" in full: suffix = "-P"
            elif "一拖十" in full or "1拖10" in full or "一拖十二" in full or "1拖12" in full: suffix = "-G"
            elif "液冷" in full: suffix = "-LC"

            p = int(power) if power == int(power) else power
            new_sku = f"AN-{code}-{p}K{suffix}"

            # 检查冲突
            conflict = [x for x in updates if x[1] == new_sku]
            if conflict:
                n = 2
                while any(x[1] == f"{new_sku}-{n}" for x in updates):
                    n += 1
                new_sku = f"{new_sku}-{n}"

            updates.append((id_, new_sku))
            print(f"  {sku:40s} → {new_sku:25s}  ({name_s[:30]})")

        if updates:
            print(f"\n🗑️  更新 {len(updates)} 条...")
            for id_, sku in updates:
                await db.execute(text("UPDATE biz_product SET sku = :sku WHERE id = :id_"),
                                 {"sku": sku, "id_": id_})
            await db.commit()
            print("✅ 完成")

            # 验证
            remaining = (await db.execute(text(
                "SELECT COUNT(*) FROM biz_product WHERE sku REGEXP '[\\x{4e00}-\\x{9fff}]'"
            ))).scalar()
            print(f"📋 剩余脏 SKU: {remaining}")


asyncio.run(main())
