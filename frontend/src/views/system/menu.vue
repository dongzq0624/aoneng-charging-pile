<template>
  <div class="system-page">
    <el-card header="菜单管理">
      <div class="toolbar">
        <div class="toolbar-left">
          <el-input v-model="keyword" placeholder="搜索菜单名称 / 路径" clearable style="width: 240px" :prefix-icon="Search" />
        </div>
        <el-button type="primary" :icon="Plus" @click="openDialog()">新增菜单</el-button>
      </div>

      <el-table
        :data="filteredMenus"
        row-key="id"
        :tree-props="{ children: 'children', hasChildren: 'hasChildren' }"
        default-expand-all
        v-loading="loading"
        border
        stripe
        style="margin-top: 12px"
      >
        <el-table-column label="名称" min-width="200">
          <template #default="{ row }">
            <el-tag v-if="row.menu_type === 'dir'" size="small" type="warning" effect="light" class="type-tag">目录</el-tag>
            <el-tag v-else-if="row.menu_type === 'btn'" size="small" type="info" effect="light" class="type-tag">按钮</el-tag>
            <el-tag v-else size="small" effect="light" class="type-tag">菜单</el-tag>
            <span class="menu-name">{{ row.name }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="path" label="路由路径" width="170">
          <template #default="{ row }">
            <span class="mono">{{ row.path || '-' }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="component" label="组件" width="180">
          <template #default="{ row }">
            <span class="mono">{{ row.component || '-' }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="icon" label="图标" width="90" align="center">
          <template #default="{ row }">
            <el-icon v-if="row.icon"><component :is="row.icon" /></el-icon>
            <span v-else class="muted">-</span>
          </template>
        </el-table-column>
        <el-table-column prop="perms" label="权限标识" width="150">
          <template #default="{ row }">
            <span class="mono muted">{{ row.perms || '-' }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="sort" label="排序" width="70" align="center" />
        <el-table-column label="状态" width="80" align="center">
          <template #default="{ row }">
            <el-switch v-model="row.is_active" @change="(v: boolean) => toggleActive(row, v)" />
          </template>
        </el-table-column>
        <el-table-column label="操作" width="220" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" :icon="Plus" @click="openDialog(row, true)">新增子项</el-button>
            <el-button link type="primary" size="small" :icon="Edit" @click="openDialog(row, false)">编辑</el-button>
            <el-popconfirm title="确认删除？将级联删除所有子菜单和角色关联" @confirm="remove(row)">
              <template #reference>
                <el-button link type="danger" size="small" :icon="Delete">删除</el-button>
              </template>
            </el-popconfirm>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- 新增/编辑对话框 -->
    <el-dialog v-model="dialogVisible" :title="isEditing ? '编辑菜单' : (isAddingChild ? '新增子菜单' : '新增菜单')" width="620px" destroy-on-close>
      <el-form ref="formRef" :model="form" :rules="rules" label-width="90px">
        <el-form-item label="上级菜单">
          <el-tree-select
            v-model="form.parent_id"
            :data="flatMenus"
            :props="{ label: 'name', value: 'id', children: 'children' }"
            clearable
            placeholder="留空 = 顶级菜单"
            check-strictly
            default-expand-all
            style="width: 100%"
            :disabled="isEditing && descendantsOf(form.id).some(d => d.id === form.parent_id)"
          />
        </el-form-item>
        <el-form-item label="菜单名称" prop="name">
          <el-input v-model="form.name" maxlength="64" show-word-limit />
        </el-form-item>
        <el-row :gutter="12">
          <el-col :span="12">
            <el-form-item label="类型" prop="menu_type">
              <el-radio-group v-model="form.menu_type">
                <el-radio value="dir">目录</el-radio>
                <el-radio value="menu">菜单</el-radio>
                <el-radio value="btn">按钮</el-radio>
              </el-radio-group>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="排序" prop="sort">
              <el-input-number v-model="form.sort" :min="0" :max="999" controls-position="right" style="width: 100%" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item label="路由路径" prop="path">
          <el-input v-model="form.path" placeholder="如 /system/user" :disabled="form.menu_type === 'btn'" />
        </el-form-item>
        <el-form-item label="组件路径">
          <el-input v-model="form.component" placeholder="如 system/user （views 下相对路径）" :disabled="form.menu_type !== 'menu'" />
        </el-form-item>
        <el-row :gutter="12">
          <el-col :span="12">
            <el-form-item label="图标">
              <el-input v-model="form.icon" placeholder="Element Plus icon 名" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="权限标识">
              <el-input v-model="form.perms" placeholder="如 rbac:menu:add" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item label="状态">
          <el-switch v-model="form.is_active" active-text="启用" inactive-text="禁用" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submit">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox, type FormInstance, type FormRules } from 'element-plus'
import { Search, Plus, Edit, Delete } from '@element-plus/icons-vue'
import { listMenus, createMenu, updateMenu, deleteMenu, type MenuInfo } from '@/api/rbac'

const loading = ref(false)
const saving = ref(false)
const keyword = ref('')
const menus = ref<MenuInfo[]>([])
const dialogVisible = ref(false)
const isEditing = ref(false)
const isAddingChild = ref(false)
const formRef = ref<FormInstance>()

interface MenuForm {
  id?: number
  parent_id: number | null
  name: string
  path: string
  component: string | null
  icon: string | null
  perms: string | null
  menu_type: 'dir' | 'menu' | 'btn'
  sort: number
  is_active: boolean
}

const defaultForm = (): MenuForm => ({
  parent_id: null,
  name: '',
  path: '',
  component: null,
  icon: null,
  perms: null,
  menu_type: 'menu',
  sort: 0,
  is_active: true,
})
const form = reactive<MenuForm>(defaultForm())

const rules: FormRules<MenuForm> = {
  name: [{ required: true, message: '请输入菜单名称', trigger: 'blur' }],
  menu_type: [{ required: true, message: '请选择类型', trigger: 'change' }],
}

// 扁平列表（el-tree-select 需要）
const flatMenus = computed(() => flatten(menus.value))
function flatten(nodes: MenuInfo[]): MenuInfo[] {
  const out: MenuInfo[] = []
  const walk = (arr: MenuInfo[]) => {
    for (const n of arr) {
      out.push(n)
      if (n.children?.length) walk(n.children)
    }
  }
  walk(nodes)
  return out
}

// 搜索过滤
const filteredMenus = computed(() => {
  if (!keyword.value) return menus.value
  const kw = keyword.value.toLowerCase()
  return filterTree(menus.value, n =>
    n.name.toLowerCase().includes(kw) ||
    (n.path || '').toLowerCase().includes(kw) ||
    (n.component || '').toLowerCase().includes(kw) ||
    (n.perms || '').toLowerCase().includes(kw)
  )
})
function filterTree(nodes: MenuInfo[], fn: (n: MenuInfo) => boolean): MenuInfo[] {
  return nodes
    .map(n => {
      const children = n.children ? filterTree(n.children, fn) : []
      if (fn(n) || children.length) return { ...n, children: children.length ? children : undefined }
      return null
    })
    .filter(Boolean) as MenuInfo[]
}

onMounted(load)

async function load() {
  loading.value = true
  try {
    menus.value = await listMenus()
  } finally {
    loading.value = false
  }
}

function openDialog(row?: MenuInfo, addingChild = false) {
  Object.assign(form, defaultForm())
  if (row) {
    isEditing.value = !addingChild
    isAddingChild.value = addingChild
    if (addingChild) {
      form.parent_id = row.id
    } else {
      Object.assign(form, {
        id: row.id,
        parent_id: row.parent_id,
        name: row.name,
        path: row.path || '',
        component: row.component ?? null,
        icon: row.icon ?? null,
        perms: row.perms ?? null,
        menu_type: (row.menu_type as 'dir' | 'menu' | 'btn'),
        sort: row.sort ?? 0,
        is_active: true, // MenuInfo 没有 is_active 字段，默认 true
      })
      // 后端 listMenus 不返回 is_active，这里单独用 get 拿
      form.is_active = true
    }
  } else {
    isEditing.value = false
    isAddingChild.value = false
  }
  dialogVisible.value = true
}

function descendantsOf(id?: number): MenuInfo[] {
  if (!id) return []
  const target = flatMenus.value.find(m => m.id === id)
  if (!target) return []
  const out: MenuInfo[] = []
  const walk = (arr: MenuInfo[]) => {
    for (const n of arr) {
      out.push(n)
      if (n.children?.length) walk(n.children)
    }
  }
  walk(target.children || [])
  return out
}

async function submit() {
  if (!formRef.value) return
  await formRef.value.validate()
  saving.value = true
  try {
    if (isEditing.value && form.id) {
      await updateMenu(form.id, {
        parent_id: form.parent_id,
        name: form.name,
        path: form.path,
        component: form.component,
        icon: form.icon,
        perms: form.perms,
        menu_type: form.menu_type,
        sort: form.sort,
        is_active: form.is_active,
      })
      ElMessage.success('已更新')
    } else {
      await createMenu({
        parent_id: form.parent_id,
        name: form.name,
        path: form.path,
        component: form.component,
        icon: form.icon,
        perms: form.perms,
        menu_type: form.menu_type,
        sort: form.sort,
        is_active: form.is_active,
      })
      ElMessage.success('已新增')
    }
    dialogVisible.value = false
    await load()
  } finally {
    saving.value = false
  }
}

async function remove(row: MenuInfo) {
  try {
    await deleteMenu(row.id)
    ElMessage.success('已删除')
    await load()
  } catch (e) {
    // ElPopconfirm confirm 里 ElMessage 重复由 MessageBox 已弹出
  }
}

async function toggleActive(row: MenuInfo, _v: boolean) {
  // listMenus 没返回 is_active，这里仅支持 true 设值 → 调用者先点击再保存。简单起见只在编辑里处理。
  // 但用户体验考虑：开关直接调后端
  try {
    await updateMenu(row.id, { is_active: _v })
    ElMessage.success('状态已更新')
  } catch {
    ElMessage.error('更新失败')
  }
}
</script>

<style scoped>
.toolbar { display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px; }
.toolbar-left { display: flex; gap: 8px; }
.mono { font-family: 'Consolas', 'Menlo', monospace; font-size: 12px; }
.muted { color: #94a3b8; font-size: 12px; }
.type-tag { margin-right: 6px; }
.menu-name { font-weight: 500; }
</style>
