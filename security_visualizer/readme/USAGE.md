## Analyze Specific Access

1. Open **Security Visualizer** from **Settings > Technical > Security > Security Dashboard**
2. Select a **User** (the current user is preselected) and a **Model** (search by
   name or technical name, e.g. `sale.order`)
3. Optionally enter a **Record ID** for specific record testing
4. The analysis refreshes automatically whenever one of these values changes
5. Review the step-by-step explanation for Create, Read, Write and Delete

## View Access Matrix

1. Open **Security Dashboard** and click the **Access Matrix** tab
2. Add the users and models to compare. The matrix is empty until at least one
   user and one model are selected, and it is regenerated automatically when the
   filters change
3. Green check = allowed, red cross = denied. Hover a cell to see why

## Quick Analysis

1. Go to **Settings > Technical > Security > Quick Analyzer**
2. Fill in the form (user, model, operation, optional record ID)
3. Click **Analyze**
4. View results in HTML summary and JSON format

## Understanding the Analysis

**Step 1: Model-Level Access (ACL)**

Shows the `ir.model.access` entries that apply to the user:
- Which entries grant each operation
- Which entries apply but do not grant it. Access rules are additive: an entry
  that does not grant a permission never revokes what another entry grants, so
  this is information, not a conflict
- The operation is denied only when no applicable entry grants it

**Step 2: Record Rules**

Shows `ir.rule` domain filters:
- **Global rules** (no groups): ALL must be satisfied - AND logic
- **Group rules**: ANY can grant access - OR logic
- Displays actual domain syntax for each rule

**Step 3: Simulation Result**

If a record ID is provided:
- Tests actual access on that specific record
- Safe, read-only simulation
- Clear explanation of final verdict (Allowed/Denied/Conditional)

## Multi-Company Security Analysis

**Analyze Company-Specific Access**

1. Open **Security Visualizer**
2. Use the multi-company analysis feature (via RPC methods)
3. View which companies a user can access data from
4. See company-related record rules

The analysis shows:
- User's assigned companies
- Current active company
- Models with company_id field
- Company-specific record rules
- Which companies grant access to records

**Company Access Matrix**

For each company and model, the read access to the records of that company is
evaluated for the user (company membership, access rights and record rules),
and the records of the company are counted both as they exist and as the user
sees them, with that company as the only active company.

## Role-Based Access Analysis

**Prerequisites**

This feature requires the `base_user_role` module to be installed.

**Analyze User Roles**

1. Open **Security Visualizer**
2. Select a user
3. View their assigned roles
4. See which groups each role grants
5. Distinguish between role-based and direct group assignments

The analysis shows:
- All roles assigned to the user
- Groups granted by each role
- Groups assigned directly (not through roles)
- Total effective groups

**Model Access with Roles**

When analyzing model access:
- See which roles grant access to the model
- Understand access through role hierarchy
- Identify if access is via role or direct group

**Enhanced Explanations**

Access decisions now include:
- Step 0: User Roles (if roles are assigned)
- Which specific roles grant the required permission
- Whether access is role-based or direct
