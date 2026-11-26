<template>
  <div class="system-page">
    <el-card header="部门管理">
      <div class="toolbar">
        <div class="toolbar-left">
          <el-input v-model="keyword" placeholder="搜索部门名称 / 编号 / 负责人" clearable style="width: 260px" :prefix-icon="Search" />
        </div>
        <el-button type="primary" :icon="Plus" @click="openDialog()">新增部门</el-button>
      </div>

      <el-table
        :data="filteredDepts"
        row-key="id"
        :tree-props="{ children: 'children', hasChildren: 'hasChildren' }"
        default-expand-all
        v-loading="loading"
        border
        stripe
        style="margin-top: 12px"
      >
        <el-table-column prop="name" label="部门名称" min-width="180">
          <template #default="{ row }">
            <el-tag v-if="row.parent_id == null" size="small" type="success" effect="light" class="type-tag">顶级</el-tag>
            <span class="dept-name">{{ row.name }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="code" label="部门编号" width="130">
          <template #default="{ row }">
            <span class="mono">{{ row.code || '-' }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="leader" label="负责人" width="120" />
        <el-table-column prop="phone" label="联系电话" width="140">
          <template #default="{ row }">
            <span class="mono">{{ row.phone || '-' }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="email" label="邮箱" width="180">
          <template #default="{ row }">
            <span class="mono muted">{{ row.email || '-' }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="sort" label="排序" width="70" align="center" />
        <el-table-column label="状态" width="80" align="center">
          <template #default="{ row }">
            <el-switch v-model="row.is_active" @change="(v: boolean) => toggleActive(row, v)" />
          </template>
        </el-table-column>
        <el-table-column label="操作" width="240" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" :icon="Plus" @click="openDialog(row, true)">新增子项</el-button>
            <el-button link type="primary" size="small" :icon="Edit" @click="openDialog(row, false)">编辑</el-button>
            <el-popconfirm title="确认删除？将级联删除所有子部门和用户关联" @confirm="remove(row)">
              <template #reference>
                <el-button link type="danger" size="small" :icon="Delete">删除</el-button>
              </template>
            </el-popconfirm>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- 新增/编辑对话框 -->
    <el-dialog v-model="dialogVisible" :title="isEditing ? '编辑部门' : (isAddingChild ? '新增子部门' : '新增部门')" width="560px" destroy-on-close>
      <el-form ref="formRef" :model="form" :rules="rules" label-width="90px">
        <el-form-item label="上级部门">
          <el-tree-select
            v-model="form.parent_id"
            :data="flatDepts"
            :props="{ label: 'name', value: 'id', children: 'children' }"
            clearable
            placeholder="留空 = 顶级部门"
            check-strictly
            default-expand-all
            style="width: 100%"
          />
        </el-form-item>
        <el-form-item label="部门名称" prop="name">
          <el-input v-model="form.name" maxlength="64" show-word-limit placeholder="如 技术研发部" />
        </el-form-item>
        <el-row :gutter="12">
          <el-col :span="12">
            <el-form-item label="部门编号">
              <el-input v-model="form.code" placeholder="如 DEPT_RD" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="排序">
              <el-input-number v-model="form.sort" :min="0" :max="999" controls-position="right" style="width: 100%" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item label="负责人">
          <el-input v-model="form.leader" placeholder="如 张三" />
        </el-form-item>
        <el-row :gutter="12">
          <el-col :span="12">
            <el-form-item label="联系电话">
              <el-input v-model="form.phone" placeholder="如 13800000000" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="邮箱">
              <el-input v-model="form.email" placeholder="如 rd@aoneng.com" />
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
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { Search, Plus, Edit, Delete } from '@element-plus/icons-vue'
import { listDepartments, createDepartment, updateDepartment, deleteDepartment, type DeptInfo } from '@/api/rbac'

const loading = ref(false)
const saving = ref(false)
const keyword = ref('')
const depts = ref<DeptInfo[]>([])
const dialogVisible = ref(false)
const isEditing = ref(false)
const isAddingChild = ref(false)
const formRef = ref<FormInstance>()

interface DeptForm {
  id?: number
  parent_id: number | null
  name: string
  code: string | null
  sort: number
  leader: string | null
  phone: string | null
  email: string | null
  is_active: boolean
}

const defaultForm = (): DeptForm => ({
  parent_id: null,
  name: '',
  code: null,
  sort: 0,
  leader: null,
  phone: null,
  email: null,
  is_active: true,
})
const form = reactive<DeptForm>(defaultForm())

const rules: FormRules<DeptForm> = {
  name: [{ required: true, message: '请输入部门名称', trigger: 'blur' }],
}

const flatDepts = computed(() => flatten(depts.value))
function flatten(nodes: DeptInfo[]): DeptInfo[] {
  const out: DeptInfo[] = []
  const walk = (arr: DeptInfo[]) => {
    for (const n of arr) {
      out.push(n)
      if (n.children?.length) walk(n.children)
    }
  }
  walk(nodes)
  return out
}

const filteredDepts = computed(() => {
  if (!keyword.value) return depts.value
  const kw = keyword.value.toLowerCase()
  return filterTree(depts.value, n =>
    n.name.toLowerCase().includes(kw) ||
    (n.code || '').toLowerCase().includes(kw) ||
    (n.leader || '').toLowerCase().includes(kw)
  )
})
function filterTree(nodes: DeptInfo[], fn: (n: DeptInfo) => boolean): DeptInfo[] {
  return nodes
    .map(n => {
      const children = n.children ? filterTree(n.children, fn) : []
      if (fn(n) || children.length) return { ...n, children: children.length ? children : undefined }
      return null
    })
    .filter(Boolean) as DeptInfo[]
}

onMounted(load)

async function load() {
  loading.value = true
  try {
    depts.value = await listDepartments()
    // listDepartments 树节点不带 is_active，默认 true
    const walk = (arr: DeptInfo[]) => {
      for (const n of arr) {
        if (n.is_active === undefined) n.is_active = true
        if (n.children?.length) walk(n.children)
      }
    }
    walk(depts.value)
  } finally {
    loading.value = false
  }
}

function openDialog(row?: DeptInfo, addingChild = false) {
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
        code: row.code ?? null,
        sort: row.sort ?? 0,
        leader: row.leader ?? null,
        phone: row.phone ?? null,
        email: row.email ?? null,
        is_active: row.is_active ?? true,
      })
    }
  } else {
    isEditing.value = false
    isAddingChild.value = false
  }
  dialogVisible.value = true
}

async function submit() {
  if (!formRef.value) return
  await formRef.value.validate()
  saving.value = true
  try {
    if (isEditing.value && form.id) {
      await updateDepartment(form.id, {
        parent_id: form.parent_id, name: form.name, code: form.code, sort: form.sort,
        leader: form.leader, phone: form.phone, email: form.email, is_active: form.is_active,
      })
      ElMessage.success('已更新')
    } else {
      await createDepartment({
        parent_id: form.parent_id, name: form.name, code: form.code, sort: form.sort,
        leader: form.leader, phone: form.phone, email: form.email, is_active: form.is_active,
      })
      ElMessage.success('已新增')
    }
    dialogVisible.value = false
    await load()
  } finally {
    saving.value = false
  }
}

async function remove(row: DeptInfo) {
  await deleteDepartment(row.id)
  ElMessage.success('已删除')
  await load()
}

async function toggleActive(row: DeptInfo, v: boolean) {
  await updateDepartment(row.id, { is_active: v })
  ElMessage.success('状态已更新')
}
</script>

<style scoped>
.toolbar { display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px; }
.toolbar-left { display: flex; gap: 8px; }
.mono { font-family: 'Consolas', 'Menlo', monospace; font-size: 12px; }
.muted { color: #94a3b8; font-size: 12px; }
.type-tag { margin-right: 6px; }
.dept-name { font-weight: 500; }
</style>
