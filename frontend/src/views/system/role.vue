<template>
  <div class="system-page">
    <el-card header="角色管理">
      <div class="toolbar">
        <div class="toolbar-left">
          <el-input v-model="keyword" placeholder="搜索角色名称 / Code" clearable style="width: 260px" :prefix-icon="Search" />
        </div>
        <el-button type="primary" :icon="Plus" @click="openDialog()">新增角色</el-button>
      </div>

      <el-table
        :data="pagedRoles"
        v-loading="loading"
        border stripe highlight-current-row
        style="margin-top: 12px"
      >
        <el-table-column type="index" label="#" width="60" align="center" :index="(i) => (page - 1) * pageSize + i + 1" />
        <el-table-column prop="name" label="角色名" width="140" />
        <el-table-column prop="code" label="Code" width="130">
          <template #default="{ row }"><span class="mono">{{ row.code }}</span></template>
        </el-table-column>
        <el-table-column prop="description" label="描述" min-width="200">
          <template #default="{ row }"><span class="muted">{{ row.description || '-' }}</span></template>
        </el-table-column>
        <el-table-column label="数据权限" width="110">
          <template #default="{ row }">
            <el-tag size="small" effect="light">{{ dataScopeLabel(row.data_scope) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="sort" label="排序" width="70" align="center" />
        <el-table-column label="状态" width="80" align="center">
          <template #default="{ row }">
            <el-switch :model-value="row.is_active" @change="(v: boolean) => toggleActive(row, v)" />
          </template>
        </el-table-column>
        <el-table-column prop="created_at" label="创建时间" width="170">
          <template #default="{ row }"><span class="mono muted">{{ row.created_at || '-' }}</span></template>
        </el-table-column>
        <el-table-column label="操作" width="310" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" :icon="Edit" @click="openDialog(row)">编辑</el-button>
            <el-button link type="primary" size="small" :icon="Menu" @click="openMenuPerm(row)">菜单权限</el-button>
            <el-button link type="primary" size="small" :icon="FolderOpened" @click="openKbPerm(row)">知识库权限</el-button>
            <el-popconfirm :title="row.code in ['admin','operator','agent'] ? '内置角色不可删除' : '确认删除？将级联清理菜单/用户/知识库关联'" :confirm-button-disabled="row.code in ['admin','operator','agent']" @confirm="remove(row)">
              <template #reference>
                <el-button link type="danger" size="small" :icon="Delete" :disabled="row.code in ['admin','operator','agent']">删除</el-button>
              </template>
            </el-popconfirm>
          </template>
        </el-table-column>
      </el-table>

      <div class="pagination-wrap">
        <el-pagination
          v-model:current-page="page" v-model:page-size="pageSize"
          :page-sizes="[10, 20, 50]" :total="filtered.length"
          layout="total, sizes, prev, pager, next, jumper" background
        />
      </div>
    </el-card>

    <!-- 新增/编辑角色对话框 -->
    <el-dialog v-model="formVisible" :title="isEditing ? '编辑角色' : '新增角色'" width="520px" destroy-on-close>
      <el-form ref="formRef" :model="form" :rules="rules" label-width="90px">
        <el-form-item label="角色 Code" prop="code">
          <el-input v-model="form.code" maxlength="32" placeholder="如 custom_manager" :disabled="isEditing && !!form.id" />
        </el-form-item>
        <el-form-item label="角色名称" prop="name">
          <el-input v-model="form.name" maxlength="64" show-word-limit />
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="form.description" type="textarea" :rows="2" maxlength="200" show-word-limit />
        </el-form-item>
        <el-row :gutter="12">
          <el-col :span="12">
            <el-form-item label="数据权限">
              <el-select v-model="form.data_scope" style="width:100%">
                <el-option label="全部数据 all" value="all" />
                <el-option label="本部门及下级 dept" value="dept" />
                <el-option label="仅本人 self" value="self" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="排序">
              <el-input-number v-model="form.sort" :min="0" :max="999" controls-position="right" style="width:100%" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item label="状态">
          <el-switch v-model="form.is_active" active-text="启用" inactive-text="禁用" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="formVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submitForm">保存</el-button>
      </template>
    </el-dialog>

    <!-- 菜单权限对话框 -->
    <el-dialog v-model="menuDialogVisible" :title="`菜单权限 — ${currentRole?.name || ''}`" width="640px" destroy-on-close>
      <div class="perm-toolbar">
        <span class="muted">勾选该角色可访问的菜单节点</span>
        <div>
          <el-button size="small" :icon="CircleCheck" @click="menuTreeRef?.setCheckedKeys(flatMenuIds, false)">全选</el-button>
          <el-button size="small" :icon="CircleClose" @click="menuTreeRef?.setCheckedKeys([], false)">清空</el-button>
          <el-button type="primary" size="small" :loading="menuSaving" :icon="Check" @click="saveMenus">保存菜单权限</el-button>
        </div>
      </div>
      <el-tree
        ref="menuTreeRef"
        :data="menuTree"
        :props="{ label: 'name', children: 'children' }"
        node-key="id" show-checkbox check-strictly default-expand-all
        :default-checked-keys="assignedMenuIds"
        v-loading="menuLoading"
        height="420"
        style="overflow-y: auto"
      >
        <template #default="{ data }">
          <span class="node-line">
            <el-tag v-if="data.menu_type === 'dir'" size="small" type="warning" effect="light" class="type-tag">目录</el-tag>
            <el-tag v-else-if="data.menu_type === 'btn'" size="small" type="info" effect="light" class="type-tag">按钮</el-tag>
            <el-tag v-else size="small" effect="light" class="type-tag">菜单</el-tag>
            <span>{{ data.name }}</span>
          </span>
        </template>
      </el-tree>
    </el-dialog>

    <!-- 知识库目录权限对话框 -->
    <el-dialog v-model="kbDialogVisible" :title="`知识库目录权限 — ${currentRole?.name || ''}`" width="720px" destroy-on-close>
      <el-alert
        :title="`未显式勾选 → 后端自动继承父目录；该角色默认 = ${defaultPermLabel}`"
        type="info" show-icon :closable="false" style="margin-bottom: 10px"
      />
      <el-table :data="kbPerms" v-loading="kbLoading" stripe height="440" empty-text="暂无知识库目录">
        <el-table-column prop="name" label="目录名" width="180" />
        <el-table-column label="查看" width="80" align="center">
          <template #default="{ row }"><el-checkbox v-model="row.perm.view" @change="savePerm(row)" /></template>
        </el-table-column>
        <el-table-column label="上传" width="80" align="center">
          <template #default="{ row }"><el-checkbox v-model="row.perm.upload" @change="savePerm(row)" /></template>
        </el-table-column>
        <el-table-column label="编辑" width="80" align="center">
          <template #default="{ row }"><el-checkbox v-model="row.perm.edit" @change="savePerm(row)" /></template>
        </el-table-column>
        <el-table-column label="删除" width="80" align="center">
          <template #default="{ row }"><el-checkbox v-model="row.perm.delete" @change="savePerm(row)" /></template>
        </el-table-column>
      </el-table>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed, onMounted, nextTick } from 'vue'
import { ElMessage, type FormInstance, type FormRules, type ElTree } from 'element-plus'
import { Search, Plus, Edit, Delete, Menu, FolderOpened, Check, CircleCheck, CircleClose } from '@element-plus/icons-vue'
import {
  listRoles, createRole, updateRole, deleteRole,
  listRoleMenus, setRoleMenus,
  listRoleKbPerms, setRoleKbPerm, listAllCategories,
  type RoleInfo, type MenuInfo
} from '@/api/rbac'

const loading = ref(false)
const keyword = ref('')
const roles = ref<RoleInfo[]>([])
const page = ref(1)
const pageSize = ref(10)

const filtered = computed(() => {
  if (!keyword.value.trim()) return roles.value
  const kw = keyword.value.toLowerCase()
  return roles.value.filter(r =>
    r.name.toLowerCase().includes(kw) || r.code.toLowerCase().includes(kw)
  )
})
const pagedRoles = computed(() => {
  const s = (page.value - 1) * pageSize.value
  return filtered.value.slice(s, s + pageSize.value)
})

onMounted(load)
async function load() {
  loading.value = true
  try { roles.value = await listRoles() } finally { loading.value = false }
}

function dataScopeLabel(s: string) {
  return { all: '全部', dept: '本部门+下级', self: '仅本人' }[s] || s
}

// ------- Role 编辑表单 -------
const formVisible = ref(false)
const isEditing = ref(false)
const saving = ref(false)
const formRef = ref<FormInstance>()
interface RoleForm {
  id?: number; code: string; name: string; description: string; data_scope: 'all' | 'dept' | 'self'; sort: number; is_active: boolean
}
const form = reactive<RoleForm>({ code: '', name: '', description: '', data_scope: 'all', sort: 0, is_active: true })
const rules: FormRules<RoleForm> = {
  code: [{ required: true, message: '请输入 Code', trigger: 'blur' }, { pattern: /^[a-z_][a-z0-9_]*$/, message: '仅小写字母/数字/下划线', trigger: 'blur' }],
  name: [{ required: true, message: '请输入角色名', trigger: 'blur' }],
}

function openDialog(row?: RoleInfo) {
  Object.assign(form, { id: undefined, code: '', name: '', description: '', data_scope: 'all' as const, sort: 0, is_active: true })
  if (row) {
    isEditing.value = true
    Object.assign(form, { id: row.id, code: row.code, name: row.name, description: row.description ?? '', data_scope: (row.data_scope as any) || 'all', sort: row.sort ?? 0, is_active: row.is_active })
  } else { isEditing.value = false }
  formVisible.value = true
}

async function submitForm() {
  if (!formRef.value) return
  await formRef.value.validate()
  saving.value = true
  try {
    if (isEditing.value && form.id) {
      await updateRole(form.id, { code: form.code, name: form.name, description: form.description, data_scope: form.data_scope, sort: form.sort, is_active: form.is_active })
      ElMessage.success('已更新')
    } else {
      await createRole({ code: form.code, name: form.name, description: form.description, data_scope: form.data_scope, sort: form.sort, is_active: form.is_active })
      ElMessage.success('已新增')
    }
    formVisible.value = false
    await load()
  } finally { saving.value = false }
}

async function remove(row: RoleInfo) {
  await deleteRole(row.id)
  ElMessage.success('已删除')
  await load()
}

async function toggleActive(row: RoleInfo, v: boolean) {
  await updateRole(row.id, { is_active: v })
  row.is_active = v
  ElMessage.success('状态已更新')
}

// ------- 菜单权限对话框 -------
const menuDialogVisible = ref(false)
const menuLoading = ref(false)
const menuSaving = ref(false)
const currentRole = ref<RoleInfo | null>(null)
const menuTree = ref<MenuInfo[]>([])
const assignedMenuIds = ref<number[]>([])
const menuTreeRef = ref<InstanceType<typeof ElTree>>()
const flatMenuIds = computed(() => {
  const out: number[] = []
  const walk = (arr: MenuInfo[]) => { for (const n of arr) { out.push(n.id); if (n.children?.length) walk(n.children) } }
  walk(menuTree.value)
  return out
})

async function openMenuPerm(row: RoleInfo) {
  currentRole.value = row
  menuDialogVisible.value = true
  menuLoading.value = true
  try {
    const res = await listRoleMenus(row.id)
    menuTree.value = res.menu_tree
    assignedMenuIds.value = res.assigned_menu_ids
    await nextTick()
    menuTreeRef.value?.setCheckedKeys(res.assigned_menu_ids, false)
  } finally { menuLoading.value = false }
}

async function saveMenus() {
  if (!currentRole.value || !menuTreeRef.value) return
  menuSaving.value = true
  try {
    const keys = menuTreeRef.value.getCheckedKeys(false) as number[]
    await setRoleMenus(currentRole.value.id, keys)
    assignedMenuIds.value = keys
    ElMessage.success(`已保存 ${keys.length} 个菜单权限`)
  } finally { menuSaving.value = false }
}

// ------- 知识库目录权限对话框 -------
const kbDialogVisible = ref(false)
const kbLoading = ref(false)
const kbPerms = ref<{ category_id: number; name: string; perm: { view: boolean; edit: boolean; delete: boolean; upload: boolean } }[]>([])

const DEFAULT_KB_PERMS: Record<string, { view: boolean; edit: boolean; delete: boolean; upload: boolean }> = {
  admin:    { view: true,  edit: true,  delete: true,  upload: true  },
  operator: { view: true,  edit: true,  delete: false, upload: true  },
  agent:    { view: true,  edit: false, delete: false, upload: false },
  custom:   { view: true,  edit: false, delete: false, upload: false },
}
const defaultPermLabel = computed(() => {
  if (!currentRole.value) return 'view'
  const p = DEFAULT_KB_PERMS[currentRole.value.code] || DEFAULT_KB_PERMS.custom
  return Object.entries(p).filter(([, v]) => v).map(([k]) => k).join(' / ')
})

async function openKbPerm(row: RoleInfo) {
  currentRole.value = row
  kbDialogVisible.value = true
  kbLoading.value = true
  try {
    const cats = await listAllCategories()
    const existing = await listRoleKbPerms(row.id)
    const existingMap = new Map(existing.map(e => [e.category_id, e.perm]))
    const defaults = DEFAULT_KB_PERMS[row.code] || DEFAULT_KB_PERMS.custom
    kbPerms.value = cats.map(c => ({
      category_id: c.id, name: c.name,
      perm: existingMap.get(c.id) ?? { ...defaults }
    }))
  } finally { kbLoading.value = false }
}

async function savePerm(row: typeof kbPerms.value[number]) {
  if (!currentRole.value) return
  try {
    await setRoleKbPerm(currentRole.value.id, { category_id: row.category_id, perm: row.perm })
    ElMessage.success('已保存')
  } catch { ElMessage.error('保存失败') }
}
</script>

<style scoped>
.toolbar { display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px; }
.mono { font-family: 'Consolas', 'Menlo', monospace; font-size: 12px; }
.muted { color: #94a3b8; font-size: 12px; }
.pagination-wrap { display: flex; justify-content: flex-end; padding-top: 14px; }
.perm-toolbar { display: flex; justify-content: space-between; align-items: center; padding: 6px 0 10px; gap: 8px; flex-wrap: wrap; }
.node-line { display: inline-flex; align-items: center; gap: 6px; }
.type-tag { margin-right: 4px; }
</style>
