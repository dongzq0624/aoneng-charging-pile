<template>
  <div class="system-page">
    <el-card header="用户管理">
      <!-- 工具栏 -->
      <div class="toolbar">
        <div class="toolbar-left">
          <el-input
            v-model="keyword"
            placeholder="搜索用户名/姓名"
            clearable
            style="width: 240px"
            :prefix-icon="Search"
            @keyup.enter="refresh"
          />
        </div>
        <div class="toolbar-right">
          <el-button :icon="Refresh" @click="refresh">刷新</el-button>
          <el-button type="primary" :icon="Plus" @click="openCreate">新增用户</el-button>
        </div>
      </div>

      <!-- 表格 -->
      <el-table :data="filtered" v-loading="loading" stripe style="margin-top: 12px">
        <el-table-column prop="id" label="ID" width="60" />
        <el-table-column prop="username" label="用户名" width="140" />
        <el-table-column prop="name" label="姓名" width="120" />
        <el-table-column label="角色" width="120">
          <template #default="{ row }">
            <el-tag :type="roleTag(row.role)" size="small" effect="light">
              {{ roleLabel(row.role) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="所属部门" min-width="200">
          <template #default="{ row }">
            <el-tag
              v-for="d in row.depts"
              :key="d.id"
              size="small"
              effect="plain"
              class="mr-1"
            >
              {{ d.name }}
            </el-tag>
            <span v-if="!row.depts?.length" class="empty">-</span>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="80">
          <template #default="{ row }">
            <el-tag :type="row.is_active ? 'success' : 'info'" size="small" effect="light">
              {{ row.is_active ? '启用' : '停用' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="280" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" :icon="Edit" @click="openEditUser(row)">
              编辑
            </el-button>
            <el-button link size="small" :icon="User" @click="openAssignRole(row)">
              分配角色
            </el-button>
            <el-popconfirm
              :title="`确定删除用户「${row.username}」？此操作不可恢复`"
              confirm-button-text="删除"
              confirm-button-type="danger"
              :disabled="row.id === currentUserId"
              @confirm="handleDelete(row)"
            >
              <template #reference>
                <el-button link type="danger" size="small" :icon="Delete" :disabled="row.id === currentUserId">
                  删除
                </el-button>
              </template>
            </el-popconfirm>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- ========== 新增/编辑用户弹窗 ========== -->
    <el-dialog
      v-model="userDialog.show"
      :title="userDialog.isNew ? '新增用户' : '编辑用户'"
      width="520px"
      :close-on-click-modal="false"
      destroy-on-close
    >
      <el-form ref="userFormRef" :model="userDialog.form" :rules="userRules" label-width="90px">
        <el-form-item label="用户名" prop="username">
          <el-input v-model="userDialog.form.username" :disabled="!userDialog.isNew" placeholder="登录账号" />
        </el-form-item>
        <el-form-item label="姓名" prop="name">
          <el-input v-model="userDialog.form.name" placeholder="真实姓名" />
        </el-form-item>
        <el-form-item :label="userDialog.isNew ? '密码' : '新密码'">
          <el-input
            v-model="userDialog.form.password"
            type="password"
            show-password
            :placeholder="userDialog.isNew ? '至少 6 位' : '留空则不修改'"
          />
        </el-form-item>
        <el-form-item label="角色" prop="role">
          <el-radio-group v-model="userDialog.form.role">
            <el-radio value="admin">管理员</el-radio>
            <el-radio value="operator">运营人员</el-radio>
            <el-radio value="engineer">运维工程师</el-radio>
            <el-radio value="agent">客服</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="所属部门">
          <el-tree-select
            v-model="userDialog.form.dept_ids"
            :data="deptTree"
            :props="{ label: 'name', value: 'id', children: 'children' }"
            multiple
            show-checkbox
            collapse-tags
            collapse-tags-tooltip
            check-strictly
            placeholder="选择部门（可多选）"
            style="width: 100%"
          />
        </el-form-item>
        <el-form-item label="状态">
          <el-switch
            v-model="userDialog.form.is_active"
            active-text="启用"
            inactive-text="停用"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="userDialog.show = false">取消</el-button>
        <el-button type="primary" :loading="userDialog.saving" @click="saveUser">
          {{ userDialog.isNew ? '创建' : '保存' }}
        </el-button>
      </template>
    </el-dialog>

    <!-- ========== 分配角色弹窗 ========== -->
    <el-dialog v-model="roleDialog.show" title="分配角色" width="480px">
      <el-form>
        <el-form-item label="角色">
          <el-checkbox-group v-model="roleDialog.role_ids">
            <el-checkbox v-for="r in roles" :key="r.id" :label="r.id">{{ r.name }}</el-checkbox>
          </el-checkbox-group>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="roleDialog.show = false">取消</el-button>
        <el-button type="primary" :loading="roleDialog.saving" @click="saveRoles">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, reactive, computed } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Search, Refresh, Plus, Edit, Delete, User } from '@element-plus/icons-vue'
import {
  listUsers, listRoles, listDepartments,
  createUser, updateUser, deleteUser, updateUserRoles,
  type UserInfo, type DeptInfo, type RoleInfo,
} from '@/api/rbac'
import { useUserStore } from '@/stores/user'

const userStore = useUserStore()
const currentUserId = computed(() => userStore.user?.id || 0)

const loading = ref(false)
const users = ref<UserInfo[]>([])
const roles = ref<RoleInfo[]>([])
const deptTree = ref<DeptInfo[]>([])
const keyword = ref('')

const userFormRef = ref()

// ========== 用户 CRUD 弹窗 ==========
const emptyForm = () => ({
  username: '', name: '', password: '',
  role: 'operator' as 'admin' | 'operator' | 'agent',
  dept_ids: [] as number[],
  is_active: true,
})
const userDialog = reactive({
  show: false,
  isNew: true,
  uid: 0,
  form: emptyForm(),
  saving: false,
})
const userRules = {
  username: [
    { required: true, message: '请输入用户名', trigger: 'blur' },
    { min: 2, max: 64, message: '长度 2-64', trigger: 'blur' },
  ],
  name: [{ required: true, message: '请输入姓名', trigger: 'blur' }],
  role: [{ required: true, message: '请选择角色', trigger: 'change' }],
}

// ========== 分配角色弹窗 ==========
const roleDialog = reactive({ show: false, uid: 0, role_ids: [] as number[], saving: false })

// ========== 过滤 ==========
const filtered = computed(() => {
  if (!keyword.value.trim()) return users.value
  const k = keyword.value.trim().toLowerCase()
  return users.value.filter(u =>
    u.username.toLowerCase().includes(k) || u.name.toLowerCase().includes(k)
  )
})

// ========== 生命周期 ==========
onMounted(async () => {
  loading.value = true
  try {
    ;[users.value, roles.value, deptTree.value] = await Promise.all([
      listUsers(), listRoles(), listDepartments(),
    ])
  } finally {
    loading.value = false
  }
})

async function refresh() {
  loading.value = true
  try {
    users.value = await listUsers()
    roles.value = await listRoles()
    deptTree.value = await listDepartments()
  } finally {
    loading.value = false
  }
}

function roleLabel(code: string): string {
  return ({ admin: '管理员', operator: '运营人员', engineer: '运维工程师', agent: '客服' } as Record<string, string>)[code] || code
}

function roleTag(code: string): 'danger' | 'primary' | 'warning' | 'info' | '' {
  return ({ admin: 'danger', operator: '', engineer: 'warning', agent: 'info' } as Record<string, any>)[code] ?? ''
}

function flattenDeptIds(tree: DeptInfo[]): number[] {
  const ids: number[] = []
  const walk = (nodes: DeptInfo[]) => {
    for (const n of nodes) {
      ids.push(n.id)
      if (n.children?.length) walk(n.children)
    }
  }
  walk(tree)
  return ids
}

// ========== 新增 / 编辑 ==========
function openCreate() {
  userDialog.isNew = true
  userDialog.uid = 0
  userDialog.form = emptyForm()
  userDialog.show = true
}

function openEditUser(row: UserInfo) {
  userDialog.isNew = false
  userDialog.uid = row.id
  userDialog.form = {
    username: row.username,
    name: row.name,
    password: '',
    role: row.role as 'admin' | 'operator' | 'agent',
    dept_ids: (row.depts || []).map(d => d.id),
    is_active: row.is_active,
  }
  userDialog.show = true
}

async function saveUser() {
  const valid = await userFormRef.value?.validate().catch(() => false)
  if (!valid) return
  userDialog.saving = true
  try {
    if (userDialog.isNew) {
      if (!userDialog.form.password || userDialog.form.password.length < 6) {
        ElMessage.warning('密码至少 6 位'); return
      }
      await createUser(userDialog.form)
      ElMessage.success('已创建')
    } else {
      const body: any = { ...userDialog.form }
      if (!body.password) delete body.password
      await updateUser(userDialog.uid, body)
      ElMessage.success('已更新')
    }
    userDialog.show = false
    users.value = await listUsers()
  } catch {
    /* request 拦截器已弹错 */
  } finally {
    userDialog.saving = false
  }
}

// ========== 删除 ==========
async function handleDelete(row: UserInfo) {
  try {
    await deleteUser(row.id)
    ElMessage.success('已删除')
    users.value = await listUsers()
  } catch { /* request 拦截器已弹错 */ }
}

// ========== 分配角色 ==========
function openAssignRole(row: UserInfo) {
  roleDialog.uid = row.id
  roleDialog.role_ids = row.roles.map(r => r.id)
  roleDialog.show = true
}

async function saveRoles() {
  roleDialog.saving = true
  try {
    await updateUserRoles(roleDialog.uid, roleDialog.role_ids)
    ElMessage.success('已更新')
    roleDialog.show = false
    users.value = await listUsers()
  } finally {
    roleDialog.saving = false
  }
}
</script>

<style scoped lang="scss">
.system-page {
  padding: 0;
  .toolbar {
    display: flex;
    justify-content: space-between;
    align-items: center;
    .toolbar-left, .toolbar-right { display: flex; gap: 10px; align-items: center; }
    .empty { color: #94a3b8; font-size: 12px; }
  }
}
.mr-1 { margin-right: 6px; }
</style>
