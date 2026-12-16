import { Rpc } from "@opencode/plugin/rpc";
import {
  HARR_WORKSPACE_RPC_EVENTS,
  HARR_WORKSPACE_RPC_ID,
  HARR_WORKSPACE_RPC_METHODS,
} from "./schema.js";

export const HarrWorkspace = Rpc.define({
  id: HARR_WORKSPACE_RPC_ID,
  methods: HARR_WORKSPACE_RPC_METHODS,
  events: HARR_WORKSPACE_RPC_EVENTS,
});

export * from "./schema.js";
