<script setup>
import { onMounted, ref } from 'vue'
import CashierPanel from '../components/CashierPanel.vue'
import KadesDashboardPanel from '../components/KadesDashboardPanel.vue'
import RoleSwitcher from '../components/RoleSwitcher.vue'
import UnitUsagePanel from '../components/UnitUsagePanel.vue'
import { useNavigation } from '../composables/useNavigation'
import { useRole } from '../composables/useRole'

const { goToLanding } = useNavigation()
const { activeRole, activeRoleMeta, setRole } = useRole()

const searchQuery = ref('')

const workspaceTabs = [
  { role: 'ADMIN_UNIT', label: 'Input Unit', badge: 'ADMIN_UNIT', icon: '✎' },
  { role: 'KASIR', label: 'Loket Kasir', badge: 'KASIR', icon: 'Rp' },
  { role: 'KEPALA_DESA', label: 'Dashboard Kepala Desa', badge: 'KEPALA_DESA', icon: '⊞' },
]

onMounted(() => {
  document.body.style.setProperty('--g1', '#dee7da')
  document.body.style.setProperty('--g2', '#c9d6ee')
})
</script>

<template>
  <div class="frame">
    <!-- NAV SELARAS LANDING PAGE -->
    <header class="nav flex-wrap">
      <div class="flex flex-wrap items-center gap-3">
        <button
          type="button"
          class="logo bg-transparent p-0"
          aria-label="Kembali ke Landing Page SIUDES"
          @click="goToLanding"
        >
          <i></i>SIUDES
        </button>
        <span class="tag">
          {{
            activeRole === 'KEPALA_DESA'
              ? '1 / Dashboard Kepala Desa'
              : activeRole === 'KASIR'
                ? '2 / Loket Kasir'
                : '3 / Input Pemakaian Unit'
          }}
        </span>
      </div>

      <div class="flex flex-wrap items-center gap-2.5">
        <div class="relative hidden md:block">
          <input
            v-model="searchQuery"
            type="search"
            placeholder="Cari pelanggan / invoice..."
            class="w-56 rounded-full border border-black/5 bg-white px-4 py-2 text-xs text-ink placeholder:text-muted outline-none transition focus:border-peri-deep"
          />
        </div>
        <RoleSwitcher />
        <button
          type="button"
          class="btn-white border border-black/10 !py-2 !px-4 text-xs font-medium"
          @click="goToLanding"
        >
          ← Kembali ke Landing
        </button>
      </div>
    </header>

    <!-- TAB NAVIGASI WORKSPACE TERSINKRONISASI DENGAN ROLESWITCHER -->
    <nav
      class="mt-1 flex flex-wrap items-center justify-between gap-3 rounded-card bg-white/80 p-2"
      aria-label="Navigasi Mode Workspace"
    >
      <div class="flex flex-wrap items-center gap-1.5">
        <button
          v-for="tab in workspaceTabs"
          :key="tab.role"
          type="button"
          class="inline-flex items-center gap-2 rounded-2xl px-4 py-2 text-xs font-medium transition-all"
          :class="
            activeRole === tab.role
              ? 'bg-ink text-white shadow-sm'
              : 'bg-transparent text-muted hover:bg-frame hover:text-ink'
          "
          @click="setRole(tab.role)"
        >
          <span>{{ tab.label }}</span>
          <span
            class="rounded-full px-2 py-0.5 text-[10px]"
            :class="
              activeRole === tab.role
                ? 'bg-lime text-ink'
                : 'bg-frame text-muted'
            "
          >
            {{ tab.badge }}
          </span>
        </button>
      </div>
      <span class="px-2 text-[11px] text-muted">
        Header aktif: <code>X-User-Role: {{ activeRole }}</code>
      </span>
    </nav>

    <!-- LAYOUT UTAMA: SIDEBAR RAIL + BENTO STAGE -->
    <div class="mt-3 flex flex-col gap-3 lg:flex-row">
      <!-- SIDEBAR RAIL -->
      <aside
        class="flex flex-row items-center justify-between gap-3 lg:w-16 lg:flex-col lg:py-1"
        aria-label="Sidebar Navigasi Cepat"
      >
        <div
          class="flex flex-row items-center gap-2 rounded-full bg-white p-2 shadow-sm lg:flex-col"
        >
          <button
            v-for="tab in workspaceTabs"
            :key="`rail-${tab.role}`"
            type="button"
            class="grid h-10 w-10 place-items-center rounded-full text-sm font-semibold transition"
            :class="
              activeRole === tab.role
                ? 'bg-forest text-lime shadow-sm'
                : 'bg-transparent text-muted hover:bg-frame hover:text-ink'
            "
            :title="tab.label"
            @click="setRole(tab.role)"
          >
            {{ tab.icon }}
          </button>
        </div>

        <div
          class="hidden flex-col items-center gap-2 rounded-full bg-white p-2 shadow-sm lg:flex"
        >
          <span
            class="grid h-10 w-10 place-items-center rounded-full text-xs text-muted"
            title="Stream SSE Aktif di Dashboard Kepala Desa"
          >
            🔔
          </span>
          <span
            class="grid h-10 w-10 place-items-center rounded-full text-xs text-muted"
            title="Header Role Otomatis"
          >
            ⚙
          </span>
        </div>

        <div
          class="grid h-11 w-11 place-items-center rounded-full border-2 border-forest bg-lime text-xs font-bold text-ink shadow-sm"
          :title="`Peran Aktif: ${activeRoleMeta.label}`"
        >
          {{ activeRoleMeta.badge }}
        </div>
      </aside>

      <!-- BENTO STAGE SESUAI PERAN -->
      <div class="min-w-0 flex-1">
        <!-- 1. MODE ADMIN_UNIT -->
        <div v-if="activeRole === 'ADMIN_UNIT'">
          <article
            class="card c-peri in p-6 flex flex-col justify-between gap-2"
          >
            <div class="flex flex-wrap items-center justify-between gap-2">
              <span class="tag bg-white/80">Peran Aktif · {{ activeRoleMeta.code }}</span>
              <span class="text-xs font-medium text-ink/75">
                {{ activeRoleMeta.endpoints.join(' · ') }}
              </span>
            </div>
            <div>
              <h1 class="m-0 text-2xl font-medium tracking-tight">
                Workspace {{ activeRoleMeta.label }}
              </h1>
              <p class="mt-1 max-w-2xl text-sm text-ink/80">
                {{ activeRoleMeta.description }}
              </p>
            </div>
          </article>
          <UnitUsagePanel />
        </div>

        <!-- 2. MODE KEPALA_DESA -->
        <KadesDashboardPanel
          v-else-if="activeRole === 'KEPALA_DESA'"
          :search-query="searchQuery"
          @switch-role="setRole"
        />

        <!-- 3. MODE KASIR -->
        <CashierPanel
          v-else
          :search-query="searchQuery"
        />
      </div>
    </div>

    <!-- FOOTER MINI -->
    <footer
      class="mt-4 flex flex-wrap items-center justify-between gap-3 px-3.5 py-4 text-xs text-muted"
    >
      <span>SIUDES · Design System Bento Grid (Albert Sans · Selaras Landing Page)</span>
      <span>Peran tersimpan di localStorage (<code>siudes_active_role</code>)</span>
    </footer>
  </div>
</template>
