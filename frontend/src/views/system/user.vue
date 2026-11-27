<template>
  <div class="system-page">
    <el-card header="用户管理">
      <el-table :data="users" v-loading="loading" stripe>
        <el-table-column prop="id" label="ID" width="60" />
        <el-table-column prop="username" label="用户名" width="140" />
        <el-table-column prop="name" label="姓名" width="120" />
        <el-table-column label="角色" min-width="240">
          <template #default="{ row }">
            <el-tag v-for="r in row.roles" :key="r.id" :type="r.code === 'admin' ? 'danger' : r.code === 'operator' ? '' : 'info'" class="mr-1">
              {{ r.name }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="80">
          <template #default="{ row }">
            <el-tag :type="row.is_active ? 'success' : 'info'">{{ row.is_active ? '启用' : '停用' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="200">
          <template #default="{ row }">
            <el-button link type="primary" :icon="User" @click="openEdit(row)">分配角色</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog v-model="dialog.show" title="分配角色" width="480px">
      <el-form>
        <el-form-item label="角色">
          <el-checkbox-group v-model="dialog.role_ids">
            <el-checkbox v-for="r in roles" :key="r.id" :label="r.id">{{ r.name }}</el-checkbox>
          </el-checkbox-group>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialog.show = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveRoles">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, reactive } from 'vue'
import { ElMessage } from 'element-plus'
import { User, Refresh } from '@element-plus/icons-vue'
import { listUsers, listRoles, updateUserRoles, type UserInfo, type RoleInfo } from '@/api/rbac'

const loading = ref(false)
const saving = ref(false)
const users = ref<UserInfo[]>([])
const roles = ref<RoleInfo[]>([])
const dialog = reactive({ show: false, uid: 0, role_ids: [] as number[] })

onMounted(async () => {
  loading.value = true
  try {
    ;[users.value, roles.value] = await Promise.all([listUsers(), listRoles()])
  } finally {
    loading.value = false
  }
})

function openEdit(row: UserInfo) {
  dialog.uid = row.id
  dialog.role_ids = row.roles.map(r => r.id)
  dialog.show = true
}

async function saveRoles() {
  saving.value = true
  try {
    await updateUserRoles(dialog.uid, dialog.role_ids)
    ElMessage.success('已更新')
    dialog.show = false
    users.value = await listUsers()
  } finally {
    saving.value = false
  }
}
</script>
